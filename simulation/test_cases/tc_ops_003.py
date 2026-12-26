"""TC-OPS-003 — Fault reset interlock.

Requirements: FADEC-OPS-004.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.operation.engine_state import EngineOperatingState
from simulation.scenarios.conditions import (
    EngineStateEqualsCondition,
    ValidatedRotorSpeedBelowCondition,
)
from simulation.scenarios.definitions import Scenario
from simulation.test_cases.commands import check, run_case, start_recording
from simulation.test_cases.tc_act_001 import check_fuel_bounds
from simulation.verification.evaluators import (
    ResetInterlockRequirementEvaluator,
)
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def fault_reset_interlock_scenario() -> Scenario:
    run = start_recording("scenario_fault_reset_interlock")
    run.at(0.10).start_engine()
    run.when_state("IDLE", by_s=12.0).set_throttle(
        0.55,
        name="set_running_throttle",
        description="Establish a turning RUNNING condition",
    )
    run.after(2.0, by_s=18.0).request_fault(description="Enter the latched FAULT state")
    fault = EngineStateEqualsCondition(EngineOperatingState.FAULT)
    run.after(0.05, also=fault, by_s=19.0).reset_fadec(
        name="reset_while_turning",
        description="Request reset while rotor speed exceeds stopped",
    )
    run.when(fault, ValidatedRotorSpeedBelowCondition(400.0), by_s=29.0).reset_fadec(
        name="reset_when_stopped",
        description="Request reset at or below the stopped threshold",
    )
    return run.finish(
        scenario_id="SCN-OPS-003",
        name="fault_reset_interlock",
        description="Enter FAULT from RUNNING, reject reset while turning, then accept reset after the validated rotor reaches the stopped threshold.",
        max_duration_s=30.0,
        end_state="OFF",
        tags=("operation", "fault", "reset", "regression"),
        requirements=checks(),
    )


def checks() -> tuple[Requirement, ...]:
    return (
        check(
            "REQ-OPS-RESET-INTERLOCK",
            "Turning reset shall be rejected and stopped reset accepted.",
            RequirementCategory.LOGICAL_INVARIANT,
            ResetInterlockRequirementEvaluator(
                turning_reset_action_id="reset_while_turning",
                stopped_reset_action_id="reset_when_stopped",
            ),
            RequirementCriticality.CRITICAL,
        ),
        check_fuel_bounds("REQ-OPS-RESET"),
    )


if __name__ == "__main__":
    run_case("TC-OPS-003")
