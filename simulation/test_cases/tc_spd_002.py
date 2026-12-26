"""TC-SPD-002 — Closed-loop throttle transient.

Requirements: FADEC-SPD-002, FADEC-SPD-003.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.scenarios.definitions import Scenario
from simulation.telemetry.events import EventType
from simulation.test_cases.commands import check, run_case, start_recording
from simulation.test_cases.tc_acc_001 import acceleration_checks
from simulation.test_cases.tc_act_001 import check_fuel_bounds
from simulation.test_cases.tc_egt_002 import check_exhaust_temperature
from simulation.verification.evaluators import (
    EventNotObservedRequirementEvaluator,
    NumericSignal,
    OvershootRequirementEvaluator,
    SettlingTimeRequirementEvaluator,
)
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def large_throttle_step_scenario() -> Scenario:
    run = start_recording("scenario_large_throttle_step")
    run.at(0.10).start_engine()
    run.when_state("IDLE", by_s=12.0).set_throttle(
        0.7,
        name="large_throttle_step",
        description="Apply a large throttle increase from idle",
    )
    run.after(10.0, by_s=24.0).mark(
        "large throttle settling window complete",
        name="settling_window_complete",
        description="End the transient evidence window",
    )
    return run.finish(
        scenario_id="SCN-TRANSIENT-001",
        name="large_throttle_step",
        description="Large acceleration demand held through a settling window.",
        max_duration_s=24.0,
        end_state="RUNNING",
        tags=("transient", "acceleration", "regression"),
        requirements=checks(),
    )


def checks() -> tuple[Requirement, ...]:
    return (
        *acceleration_checks(),
        check(
            "REQ-TRANSIENT-OVERSHOOT",
            "Rotor-speed overshoot shall remain below 3 percent.",
            RequirementCategory.TRANSIENT,
            OvershootRequirementEvaluator(
                reference_action_id="large_throttle_step",
                signal=NumericSignal.VALIDATED_ROTOR_SPEED_RPM,
                maximum_overshoot_percent=3.0,
                strict=True,
                evaluation_duration_s=8.0,
            ),
        ),
        check(
            "REQ-TRANSIENT-SETTLING",
            "Rotor speed shall settle within 2 percent for 0.5 seconds within 10 seconds.",
            RequirementCategory.STEADY_STATE,
            SettlingTimeRequirementEvaluator(
                reference_action_id="large_throttle_step",
                signal=NumericSignal.VALIDATED_ROTOR_SPEED_RPM,
                tolerance_percent=2.0,
                dwell_time_s=0.5,
                maximum_settling_time_s=10.0,
            ),
        ),
        check(
            "REQ-TRANSIENT-NO-CRITICAL",
            "No critical protection request shall occur.",
            RequirementCategory.PROTECTION,
            EventNotObservedRequirementEvaluator(
                EventType.CRITICAL_PROTECTION_REQUESTED
            ),
            RequirementCriticality.CRITICAL,
        ),
        check_exhaust_temperature("REQ-TRANSIENT", after="large_throttle_step"),
        check_fuel_bounds("REQ-TRANSIENT"),
    )


if __name__ == "__main__":
    run_case("TC-SPD-002")
