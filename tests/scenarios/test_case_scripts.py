"""Editable procedures feed the regular CLI, scenario library and campaign plans."""

import runpy
import sys
from dataclasses import replace

import pytest

from simulation.campaigns import cli
from simulation.campaigns.config import CAMPAIGNS, validate
from simulation.scenarios.conditions import ElapsedAfterActionCondition
from simulation.scenarios.triggers import WhenConditionTrigger
from simulation.test_cases import SCRIPT_DIR, script_name
from simulation.test_cases.commands import start_recording
from simulation.test_cases.tc_spd_002 import large_throttle_step_scenario
from simulation.verification.test_cases import fadec_test_case_catalog


def test_each_catalogue_case_has_one_direct_entry_point(monkeypatch):
    calls = []

    def run(arguments):
        calls.append(arguments)
        return 3

    monkeypatch.setattr(cli, "main", run)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    options = ["--profile", "jetcat-p550-pro"]
    cases = fadec_test_case_catalog().test_cases
    names = {script_name(case.test_case_id) for case in cases}
    assert names == {path.name for path in SCRIPT_DIR.glob("tc_*.py")}
    assert len(names) == len(cases)
    for case in cases:
        path = SCRIPT_DIR / script_name(case.test_case_id)
        monkeypatch.setattr(sys, "argv", [str(path), *options])
        with pytest.raises(SystemExit) as result:
            runpy.run_path(str(path), run_name="__main__")
        assert result.value.code == 3
        assert calls.pop() == ["test", case.test_case_id, *options]
    assert not calls
    assert script_name("TC-../../commands") is None
    assert script_name("TC-UNKNOWN-999") is None


def test_speed_and_acceleration_share_the_scripted_recording():
    tests = ("TC-SPD-002", "TC-ACC-001")
    plan = validate(replace(CAMPAIGNS["engine-response"], test_cases=tests))
    expected = large_throttle_step_scenario()
    assert len(plan.executions) == 1
    assert set(tests) <= set(plan.tests)
    (actual,) = plan.scenarios
    assert actual.actions == expected.actions
    assert actual.recording == expected.recording
    assert actual.requirements == expected.requirements
    assert "REQ-TRANSIENT-ACCEL-LIMIT" in {
        r.requirement_id for r in actual.requirements
    }


def test_recording_uses_simulation_time_and_named_triggers():
    run = start_recording("example")
    run.at(0.1).start_engine()
    run.when_state("IDLE", by_s=12).set_throttle(0.7)
    run.after(1, by_s=15).mark("First sample")
    run.after(1, by_s=17).set_throttle(0.0)
    run.after(3, since="set_throttle", by_s=20).shutdown()
    procedure = run.finish(
        scenario_id="example",
        name="example",
        description="A single throttle step",
        max_duration_s=30,
        requirements=(),
        tags=(),
        end_state="OFF",
    )
    assert procedure.recording.enabled and procedure.recording.run_name == "example"
    start, throttle, marker, idle, shutdown = procedure.actions
    assert start.trigger.time_s == 0.1
    assert throttle.throttle_demand == 0.7
    assert idle.action_id == "set_throttle_2"
    assert marker.trigger == WhenConditionTrigger(
        ElapsedAfterActionCondition(throttle.action_id, 1), timeout_s=15
    )
    assert shutdown.trigger == WhenConditionTrigger(
        ElapsedAfterActionCondition(throttle.action_id, 3), timeout_s=20
    )


def test_invalid_edits_are_rejected_before_execution():
    run = start_recording("invalid")
    with pytest.raises(ValueError, match="preceding"):
        run.after(1, by_s=2)
    with pytest.raises(ValueError, match="finite"):
        run.at(float("nan"))
    run.at(0).start_engine()
    with pytest.raises(ValueError, match="preceding"):
        run.after(0, since="typo", by_s=5)
    with pytest.raises(ValueError, match="non-negative"):
        run.after(-1, by_s=5)
    with pytest.raises(ValueError, match="finite"):
        run.when_state("IDLE", by_s=float("inf"))
    with pytest.raises(ValueError, match="finite"):
        run.at(1).set_throttle(float("nan"))
