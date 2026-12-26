"""TC-DEC-001 — Fuel-deceleration limiting.

Requirements: FADEC-DEC-001.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.protection.types import ProtectionLimiter
from simulation.scenarios.definitions import Scenario
from simulation.telemetry.events import EventType
from simulation.test_cases.commands import check, run_case, start_recording
from simulation.test_cases.tc_act_001 import check_fuel_bounds
from simulation.test_cases.tc_egt_002 import check_exhaust_temperature
from simulation.test_cases.tc_ops_002 import check_shutdown_time
from simulation.verification.evaluators import (
    EventObservedRequirementEvaluator,
    ProtectionLimiterObservedRequirementEvaluator,
)
from simulation.verification.requirements import Requirement, RequirementCategory


def rapid_throttle_reduction_scenario() -> Scenario:
    run = start_recording("scenario_rapid_reduction")
    run.at(0.10).start_engine()
    run.when_state("IDLE", by_s=12.0).set_throttle(
        0.7, name="set_high_throttle", description="Establish a high running condition"
    )
    run.after(6.0, by_s=22.0).set_throttle(
        0.3, name="rapid_reduction", description="Apply a rapid throttle reduction"
    )
    run.after(5.0, by_s=28.0).shutdown(
        description="Request shutdown after lower-speed settling"
    )
    return run.finish(
        scenario_id="SCN-TRANSIENT-002",
        name="rapid_throttle_reduction",
        description="High running condition followed by rapid reduction and shutdown.",
        max_duration_s=32.0,
        end_state="OFF",
        tags=("transient", "deceleration", "shutdown", "regression"),
        requirements=checks(),
    )


def checks() -> tuple[Requirement, ...]:
    return (
        check(
            "REQ-DECEL-LIMITER",
            "Deceleration limiting shall constrain the rapid fuel reduction.",
            RequirementCategory.PROTECTION,
            ProtectionLimiterObservedRequirementEvaluator(
                ProtectionLimiter.DECELERATION,
                require_fuel_reduction=False,
                reference_action_id="rapid_reduction",
            ),
        ),
        check(
            "REQ-DECEL-EVENT",
            "Deceleration limiter activation shall be recorded.",
            RequirementCategory.PROTECTION,
            EventObservedRequirementEvaluator(EventType.LIMITER_ACTIVATED),
        ),
        check_shutdown_time(
            "REQ-DECEL-SHUTDOWN",
            "Shutdown shall reach OFF despite deceleration limiting.",
        ),
        check_exhaust_temperature("REQ-DECEL", after="set_high_throttle"),
        check_fuel_bounds("REQ-DECEL"),
    )


if __name__ == "__main__":
    run_case("TC-DEC-001")
