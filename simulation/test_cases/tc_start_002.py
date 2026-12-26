"""TC-START-002 — Hung-start timeout.

Requirements: FADEC-START-002.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.scenarios.definitions import Scenario
from simulation.telemetry.events import EventType
from simulation.test_cases.commands import check, run_case, start_recording
from simulation.test_cases.tc_act_001 import check_fuel_bounds
from simulation.verification.evaluators import (
    ActuatorInvariant,
    ActuatorInvariantRequirementEvaluator,
    EventObservedRequirementEvaluator,
    HungStartTimeoutRequirementEvaluator,
)
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def hung_start_timeout_scenario() -> Scenario:
    run = start_recording("scenario_hung_start_timeout")
    run.at(0.0).block_fuel_delivery(description="Prevent combustion and IDLE entry")
    run.at(0.10).start_engine()
    run.when_event(EventType.START_TIMEOUT_ACTIVATED, by_s=11.0).mark(
        "hung-start timeout observed",
        name="start_timeout_observed",
        description="Mark the supervised hung-start response",
    )
    return run.finish(
        scenario_id="SCN-START-002",
        name="hung_start_timeout",
        description="Inject complete physical fuel-delivery loss, request start, and retain the stimulus through the configured 10-second timeout.",
        max_duration_s=12.0,
        end_state="FAULT",
        tags=("start", "hung-start", "timeout", "regression"),
        requirements=checks(),
    )


def checks() -> tuple[Requirement, ...]:
    return (
        check(
            "REQ-START-HUNG-TIMEOUT",
            "An unsuccessful start shall enter safe FAULT in 10 seconds.",
            RequirementCategory.STATE_TIMING,
            HungStartTimeoutRequirementEvaluator(
                start_action_id="start",
                maximum_start_duration_s=10.0,
            ),
            RequirementCriticality.CRITICAL,
        ),
        check(
            "REQ-START-HUNG-EVENT",
            "The hung-start timeout shall be recorded.",
            RequirementCategory.STATE_TIMING,
            EventObservedRequirementEvaluator(EventType.START_TIMEOUT_ACTIVATED),
            RequirementCriticality.CRITICAL,
        ),
        check(
            "REQ-START-HUNG-FAULT-FUEL",
            "Fuel shall remain zero after the hung-start FAULT.",
            RequirementCategory.ACTUATOR_SAFETY,
            ActuatorInvariantRequirementEvaluator(ActuatorInvariant.FUEL_ZERO_IN_FAULT),
            RequirementCriticality.CRITICAL,
        ),
        check_fuel_bounds("REQ-START-HUNG"),
    )


if __name__ == "__main__":
    run_case("TC-START-002")
