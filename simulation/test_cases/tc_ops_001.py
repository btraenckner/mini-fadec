"""TC-OPS-001 — Normal start to idle.

Requirements: FADEC-OPS-001, FADEC-OPS-002.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.operation.engine_state import EngineOperatingState
from simulation.scenarios.conditions import EngineStateEqualsCondition
from simulation.scenarios.definitions import Scenario
from simulation.telemetry.events import EventType
from simulation.test_cases.commands import check, run_case, start_recording
from simulation.test_cases.tc_act_001 import check_fuel_bounds
from simulation.test_cases.tc_act_002 import check_off_fuel
from simulation.test_cases.tc_act_003 import check_starter_disengaged
from simulation.test_cases.tc_egt_002 import check_exhaust_temperature
from simulation.test_cases.tc_ops_002 import check_shutdown_time
from simulation.verification.evaluators import (
    EventNotObservedRequirementEvaluator,
    StateReachedWithinRequirementEvaluator,
    StateSequenceRequirementEvaluator,
)
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def normal_lifecycle_scenario() -> Scenario:
    run = start_recording("scenario_normal_lifecycle")
    run.at(0.10).start_engine(description="Request engine startup")
    run.when_state("IDLE", by_s=12.0).set_throttle(
        0.55,
        name="set_moderate_throttle",
        description="Set moderate running demand after idle",
    )
    run.after(5.0, by_s=20.0).set_throttle(
        0.0, name="return_to_idle", description="Return throttle demand to idle"
    )
    run.after(
        0.0, also=EngineStateEqualsCondition(EngineOperatingState.IDLE), by_s=22.0
    ).shutdown(description="Request shutdown after returning to idle")
    return run.finish(
        scenario_id="SCN-NORMAL-001",
        name="normal_start_run_shutdown",
        description="Normal startup, moderate operation, return to idle, and shutdown.",
        max_duration_s=25.0,
        time_step_s=0.01,
        end_state="OFF",
        tags=("normal", "lifecycle", "regression"),
        requirements=checks(),
    )


def checks() -> tuple[Requirement, ...]:
    return (
        check(
            "REQ-NORMAL-STATE-SEQUENCE",
            "The normal start sequence shall progress from OFF to IDLE in order.",
            RequirementCategory.STATE_SEQUENCE,
            StateSequenceRequirementEvaluator(
                (
                    EngineOperatingState.OFF,
                    EngineOperatingState.CRANKING,
                    EngineOperatingState.IGNITION,
                    EngineOperatingState.IDLE,
                ),
                prefix_only=True,
            ),
            RequirementCriticality.CRITICAL,
        ),
        check(
            "REQ-NORMAL-LIFECYCLE-SEQUENCE",
            "The normal lifecycle shall follow the expected state sequence.",
            RequirementCategory.STATE_SEQUENCE,
            StateSequenceRequirementEvaluator(
                (
                    EngineOperatingState.OFF,
                    EngineOperatingState.CRANKING,
                    EngineOperatingState.IGNITION,
                    EngineOperatingState.IDLE,
                    EngineOperatingState.RUNNING,
                    EngineOperatingState.IDLE,
                    EngineOperatingState.SHUTDOWN,
                    EngineOperatingState.OFF,
                )
            ),
            RequirementCriticality.CRITICAL,
        ),
        check(
            "REQ-NORMAL-IDLE-TIME",
            "IDLE shall be reached within 10 seconds after startup request.",
            RequirementCategory.STATE_TIMING,
            StateReachedWithinRequirementEvaluator(
                EngineOperatingState.IDLE,
                "start",
                maximum_elapsed_s=10.0,
            ),
        ),
        check_shutdown_time(
            "REQ-NORMAL-SHUTDOWN-TIME",
            "OFF shall be reached within 8 seconds after shutdown request.",
            criticality=RequirementCriticality.MAJOR,
        ),
        check(
            "REQ-NORMAL-NO-FAULT",
            "No automatic FAULT request shall occur during normal operation.",
            RequirementCategory.LOGICAL_INVARIANT,
            EventNotObservedRequirementEvaluator(EventType.AUTOMATIC_FAULT_REQUESTED),
            RequirementCriticality.CRITICAL,
        ),
        check(
            "REQ-NORMAL-NO-HARD-OVERSPEED",
            "No hard overspeed event shall occur during normal operation.",
            RequirementCategory.PROTECTION,
            EventNotObservedRequirementEvaluator(EventType.HARD_OVERSPEED_ACTIVATED),
            RequirementCriticality.CRITICAL,
        ),
        check_off_fuel(),
        check_starter_disengaged(),
        check_exhaust_temperature("REQ-NORMAL"),
        check_fuel_bounds("REQ-NORMAL"),
    )


if __name__ == "__main__":
    run_case("TC-OPS-001")
