"""Integration with real scenarios, including failure and cancellation."""

import csv
from dataclasses import replace
from threading import Event
from zipfile import ZipFile

import pytest

from simulation.campaigns.cli import main
from simulation.campaigns.config import CAMPAIGNS, load_campaign, validate
from simulation.campaigns.evidence import (
    inspect_package,
    prepare_package,
    read_object,
    render_report,
)
from simulation.campaigns.manager import run_campaign
from simulation.test_cases import SCRIPT_SOURCES


def test_repeated_campaign_is_portable_and_tampering_is_detected(tmp_path):
    c = replace(
        CAMPAIGNS["smoke"],
        test_cases=("TC-START-001",),
        output=str(tmp_path),
        repetitions=2,
    )
    result = run_campaign(c)
    assert result.exit_code == 0
    path = result.directory
    assert (
        validate(load_campaign(str(path / "campaign.json"))).campaign
        == validate(c).campaign
    )
    summary = inspect_package(path)
    assert summary["coverage"]["verdicts"] == {"PASS": 1, "NOT_RUN": 25}
    assert (path / "report.md").read_text() == render_report(summary)
    assert main(["inspect", str(path)]) == 0
    assert main(["report", str(path), "--output", str(tmp_path / "export.md")]) == 0
    assert main(["report", str(path), "--output", str(path / "report.md")]) == 2
    with (path / "matrix.csv").open(newline="") as stream:
        links = [row for row in csv.DictReader(stream) if row["execution_id"]]
    assert len(links) == 2
    assert links[0]["evidence"] != links[1]["evidence"]
    for row in links:
        assert row["test"] == "TC-START-001"
        assert row["requirement_verdict"] == "PASS"
        assert (path / row["configuration"]).exists()
        assert row["evaluator"] in (path / row["evidence"]).read_text()
    manifest = read_object(path / "manifest.json")
    assert manifest["dependencies"]["pathsim"] == "0.24.0"
    assert manifest["software_configuration"]["calibration_id"]
    assert manifest["plant"]["model_limitations"]
    assert set(manifest["git"]) == {"branch", "commit", "dirty"}
    (path / links[0]["evidence"]).write_text("{}")
    with pytest.raises(ValueError, match="checksum"):
        inspect_package(path)
    assert main(["inspect", str(path)]) == 2


def test_evidence_keeps_the_loaded_script_even_after_an_edit(tmp_path, monkeypatch):
    plan = validate(replace(CAMPAIGNS["engine-response"], output=str(tmp_path)))
    name = "tc_spd_002.py"
    loaded = SCRIPT_SOURCES[name] + b"\n# Earlier revision\n"
    monkeypatch.setitem(SCRIPT_SOURCES, name, loaded)
    directory = prepare_package(plan)
    with ZipFile(directory / "source.zip") as archive:
        member = f"simulation/test_cases/{name}"
        assert archive.namelist().count(member) == 1
        assert archive.read(member) == loaded
        assert (
            archive.read("simulation/test_cases/commands.py")
            == SCRIPT_SOURCES["commands.py"]
        )


def test_cancellation_does_not_run_the_remainder_and_preserves_partial_record(tmp_path):
    cancel = Event()
    c = replace(CAMPAIGNS["standard"], output=str(tmp_path))
    result = run_campaign(c, cancel=cancel, progress=lambda _: cancel.set())
    assert result.exit_code == 130
    summary = inspect_package(result.directory)
    assert summary["execution"] == "CANCELLED"
    assert summary["runs"][0]["execution"] == "CANCELLED"
    assert all(r["execution"] == "NOT_RUN" for r in summary["runs"][1:])
    assert "PASS" not in summary["coverage"]["verdicts"]
    assert (
        read_object(
            result.directory / summary["runs"][0]["directory"] / "metadata.json"
        )["completion_status"]
        == "incomplete"
    )
    other = run_campaign(c, cancel=cancel)
    assert other.directory != result.directory
    assert other.exit_code == 130


def test_runner_construction_failure_retains_all_planned_rows(tmp_path, monkeypatch):
    def broken(*args):
        raise RuntimeError("controlled setup error")

    monkeypatch.setattr(
        "simulation.campaigns.manager.ScenarioRunner.prepare_scenario", broken
    )
    result = run_campaign(replace(CAMPAIGNS["smoke"], output=str(tmp_path)))
    assert result.exit_code == 2
    assert result.summary["coverage"]["verdicts"]["ERROR"] == 2
    assert "controlled setup error" in (result.directory / "report.md").read_text()


@pytest.mark.experimental
def test_experimental_failure_exit_and_diagnostic(tmp_path):
    assert main(["run", "latency", "--output", str(tmp_path)]) == 1
    summary = inspect_package(next(tmp_path.iterdir()))
    assert summary["verdict"] == "FAIL"
    assert summary["execution"] == "COMPLETED"
    assert "REQ-RPM-FUEL-CUTOFF" in render_report(summary)


def test_cli_validation_and_selection(tmp_path):
    assert main(["list"]) == main(["tests"]) == main(["show", "standard"]) == 0
    assert main(["validate", "standard"]) == 0
    assert main(["run", "unknown", "--output", str(tmp_path)]) == 2
    assert (
        main(
            [
                "test",
                "TC-START-001",
                "--plant",
                "pathsim_greybox_v1",
                "--output",
                str(tmp_path),
            ]
        )
        == 0
    )
    assert inspect_package(next(tmp_path.iterdir()))["plant"] == "pathsim_greybox_v1"


def test_environment_challenges_are_insufficient_for_physical_coverage(tmp_path):
    result = run_campaign(replace(CAMPAIGNS["ambient"], output=str(tmp_path)))
    assert result.exit_code == 3
    assert result.summary["execution"] == "COMPLETED"
    assert all(r["verdict"] == "PASS" for r in result.summary["runs"])
    assert result.summary["verdict"] == "INCOMPLETE"
    row = next(
        r for r in result.summary["requirements"] if r["requirement"] == "FADEC-ENV-001"
    )
    assert row["verdict"] == "INCOMPLETE"
    assert "ambient" in row["gap"]


def test_repetition_mismatch_blocks_campaign_even_if_checks_pass(tmp_path, monkeypatch):
    from simulation.campaigns import manager

    original = manager.digest

    def changed(path):
        value = original(path)
        return value + ("different" if "run-0002" in path.parts else "")

    monkeypatch.setattr(manager, "digest", changed)
    result = run_campaign(
        replace(
            CAMPAIGNS["smoke"],
            output=str(tmp_path),
            repetitions=2,
            test_cases=("TC-START-001",),
        )
    )
    assert result.exit_code == 2
    assert "repetition mismatch" in result.summary["runs"][-1]["diagnostic"]
    assert result.summary["coverage"]["verdicts"]["ERROR"] == 1
