"""Write-once campaign packages and offline verification of recorded artifacts."""

import csv
import hashlib
import json
import platform
import sys
import zipfile
from dataclasses import asdict, replace
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4

from simulation.campaigns.config import Plan
from simulation.plants.factory import create_engine_plant
from simulation.scenarios.serialization import scenario_to_dict
from simulation.scheduling.presets import get_scheduler_preset
from simulation.telemetry.metadata import collect_git_metadata
from simulation.test_cases import SCRIPT_DIR, SCRIPT_SOURCES
from simulation.verification.baseline import fadec_control_requirements_baseline
from simulation.verification.serialization import write_json_exclusive
from simulation.verification.test_cases import fadec_test_case_catalog

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "1.0"
RUN_FILES = (
    "metadata.json",
    "scenario.json",
    "requirements.json",
    "report.md",
    "telemetry.csv",
    "events.csv",
    "snapshots.csv",
)


def digest(path: Path) -> str:
    checksum = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def read_object(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected an object in {path}")
    return data


def prepare_package(plan: Plan) -> Path:
    c = plan.campaign
    stamp = datetime.now(timezone.utc)
    git = collect_git_metadata(ROOT)
    directory = (
        Path(c.output) / f"{stamp:%Y%m%dT%H%M%SZ}_{c.campaign_id}_{uuid4().hex[:10]}"
    )
    directory.mkdir(parents=True, exist_ok=False)
    write_json_exclusive(directory / "campaign.json", asdict(c))
    write_json_exclusive(
        directory / "baseline.json", fadec_control_requirements_baseline().to_dict()
    )
    write_json_exclusive(
        directory / "catalog.json", fadec_test_case_catalog().to_dict()
    )
    write_json_exclusive(
        directory / "scenarios.json", [scenario_to_dict(s) for s in plan.scenarios]
    )
    profile = plan.profile
    definition = replace(
        profile.engine_definition, plant=plan.scenarios[0].plant_config_override
    )
    plant = create_engine_plant(definition.plant)
    # A dirty flag alone cannot reproduce uncommitted simulation changes.
    with zipfile.ZipFile(
        directory / "source.zip", "x", zipfile.ZIP_DEFLATED
    ) as archive:
        for source in sorted((ROOT / "simulation").rglob("*.py")):
            if (
                source.parent != SCRIPT_DIR
                and source.is_file()
                and not source.is_symlink()
            ):
                archive.write(source, source.relative_to(ROOT))
        for name, data in SCRIPT_SOURCES.items():
            archive.writestr((SCRIPT_DIR / name).relative_to(ROOT).as_posix(), data)
        for filename in (
            "requirements-dev.txt",
            "requirements-lock.txt",
            "pyproject.toml",
        ):
            if (ROOT / filename).exists():
                archive.write(ROOT / filename, filename)
    write_json_exclusive(
        directory / "manifest.json",
        {
            "schema_version": SCHEMA,
            "campaign_id": c.campaign_id,
            "started_utc": stamp.isoformat(),
            "git": asdict(git),
            "python": sys.version,
            "platform": platform.platform(),
            "dependencies": {
                name: version(name)
                for name in (
                    "pathsim",
                    "numpy",
                    "scipy",
                    "matplotlib",
                )
            },
            "configuration": "campaign.json",
            "source": "source.zip",
            "requirements": "baseline.json",
            "catalog": "catalog.json",
            "scenarios": "scenarios.json",
            "profile_fidelity": profile.fidelity.value,
            "compatibility_issues": [
                asdict(issue) for issue in profile.compatibility_issues
            ],
            "engine_definition": definition.to_dict(),
            "software_configuration": profile.fadec_calibration.to_dict(),
            "plant": plant.get_metadata(),
            "validity": "Educational SIL only. Physical and environmental validation open.",
            "schedulers": {
                name: get_scheduler_preset(name)
                for name in sorted({r.scheduler for r in plan.executions})
            },
            "selected_tests": plan.tests,
            "executions": [
                dict(
                    execution_id=r.execution_id,
                    scenario_id=r.scenario_id,
                    seed=r.seed,
                    repetition=r.repetition,
                    scheduler=r.scheduler,
                )
                for r in plan.executions
            ],
        },
    )
    return directory


def _csv_count(path: Path, field: str) -> int:
    with path.open(encoding="utf-8", newline="") as stream:
        rows = csv.reader(stream)
        header = next(rows, [])
        if field not in header:
            raise ValueError(f"Missing {field} in {path.name}")
        count = 0
        for row in rows:
            if len(row) != len(header):
                raise ValueError(f"Malformed {path.name}")
            count += 1
        return count


def verify_recording(path: Path, snapshot_count: int) -> None:
    for name in RUN_FILES:
        if not (path / name).stat().st_size:
            raise ValueError(f"Empty evidence file {name}")
    metadata = read_object(path / "metadata.json")
    for filename, key, required in (
        ("snapshots.csv", "snapshot_sequence_number", snapshot_count),
        ("telemetry.csv", "simulation_time_s", metadata["telemetry_sample_count"]),
        ("events.csv", "event_type", metadata["event_count"]),
    ):
        if not required or _csv_count(path / filename, key) != required:
            raise ValueError(f"Missing or incomplete {filename}")


def render_report(summary: dict) -> str:
    cov = summary["coverage"]
    comparison = []
    if summary.get("compatibility_issues"):
        issues_text = ", ".join(summary["compatibility_issues"])
        comparison = [
            "**SIL comparison only.** Fixed controller "
            + summary["software_configuration"]
            + ".",
            f"Declared mismatches include {issues_text}.",
            "",
        ]
    lines = [
        f"# {summary['campaign_id']} | {summary['verdict']}",
        "",
        summary["description"],
        "",
        f"Execution **{summary['execution']}** · {summary['engine_profile']} · {summary['plant']}",
        "",
        *comparison,
        "Educational SIL evidence against the selected draft objectives. "
        "Physical validation remains open.",
        "",
        f"{cov['planned']} planned requirements · {cov['implemented']} fully implemented · "
        f"{cov['executed']} executed · {cov['verdicts'].get('PASS', 0)} passing",
        "",
        "[Manifest](manifest.json) · [Configuration](campaign.json) · "
        "[Baseline](baseline.json) · [Catalogue](catalog.json) · "
        "[Verification matrix](matrix.csv) · [JSON](summary.json)",
        "",
        "## Executions",
        "",
        "| Run | Scenario | Seed | Repeat | Scheduler | Execution | Verdict |",
        "|---|---|---:|---:|---|---|---|",
    ]
    issues = []
    for run in summary["runs"]:
        link = run["execution_id"]
        if run["directory"] and run["verdict"] != "ERROR":
            link = f"[{link}]({run['directory']}/report.md)"
        lines.append(
            f"| {link} | {run['scenario_id']} | {run['seed']} | {run['repetition']} | "
            f"{run['scheduler']} | {run['execution']} | {run['verdict']} |"
        )
        if run["diagnostic"]:
            issues.append(f"- {link} {run['diagnostic']}")
        for result in run["results"]:
            if result["status"] != "PASS":
                evidence = result["evidence"]
                details = ", ".join(
                    f"{label} {evidence[field]}"
                    for field, label in (
                        ("measured_value", "measured"),
                        ("margin", "margin"),
                        ("first_violation_time_s", "first violation in s"),
                    )
                    if evidence[field] is not None
                )
                issues.append(
                    f"- {link} {result['requirement_id']} **{result['status']}** "
                    f"{result['message']}" + (f" ({details})" if details else "")
                )
    if issues:
        lines.extend(["", "## Diagnostics and exclusions", "", *issues])
    lines.extend(
        ["", "## Formal tests", "", "| Test | In scope | Verdict |", "|---|---|---|"]
    )
    lines.extend(
        f"| {t['test']} | {t['selected']} | {t['verdict']} |" for t in summary["tests"]
    )
    lines.extend(
        [
            "",
            "## Baseline coverage and open gaps",
            "",
            "| Objective | Test | Verdict | Limitation |",
            "|---|---|---|---|",
        ]
    )
    for item in summary["requirements"]:
        lines.append(
            f"| {item['requirement']} {item['title']} | {', '.join(item['tests'])} | "
            f"{item['verdict']} | {item['gap']} |"
        )
    return "\n".join(lines) + "\n"


def finish_package(path: Path, summary: dict) -> None:
    rows = summary["matrix"]
    with (path / "matrix.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with (path / "report.md").open("x", encoding="utf-8") as stream:
        stream.write(render_report(summary))
    write_json_exclusive(path / "summary.json", summary)
    # Last file is a completion marker and detects accidental edits or lost files.
    write_json_exclusive(
        path / "checksums.json",
        {
            p.relative_to(path).as_posix(): digest(p)
            for p in sorted(path.rglob("*"))
            if p.is_file()
        },
    )


def inspect_package(path: Path) -> dict:
    checksums = read_object(path / "checksums.json")
    required = {
        "campaign.json",
        "baseline.json",
        "catalog.json",
        "scenarios.json",
        "manifest.json",
        "matrix.csv",
        "summary.json",
        "report.md",
        "source.zip",
    }
    if not required <= checksums.keys():
        raise ValueError("Incomplete campaign package")
    for name, expected in checksums.items():
        artifact = (path / name).resolve()
        if not artifact.is_relative_to(path.resolve()) or digest(artifact) != expected:
            raise ValueError(f"Evidence checksum mismatch for {name}")
    summary = read_object(path / "summary.json")
    if summary.get("schema_version") != SCHEMA:
        raise ValueError("Unsupported summary schema")
    for run in summary["runs"]:
        if run["verdict"] == "PASS" and (
            not run["directory"]
            or any(f"{run['directory']}/{name}" not in checksums for name in RUN_FILES)
        ):
            raise ValueError(f"Incomplete evidence for {run['execution_id']}")
    return summary
