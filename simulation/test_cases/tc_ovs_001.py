"""TC-OVS-001 — Soft-overspeed intervention.

Requirements: FADEC-OVS-001.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.protection.types import ProtectionLimiter
from simulation.scenarios.definitions import Scenario
from simulation.sensors.fault_injection import DriftSensorFault, SensorChannel
from simulation.telemetry.events import EventType
from simulation.test_cases.commands import check, run_case, start_recording
from simulation.test_cases.tc_act_001 import check_fuel_bounds
from simulation.verification.evaluators import (
    EventNotObservedRequirementEvaluator,
    EventObservedRequirementEvaluator,
    ProtectionLimiterObservedRequirementEvaluator,
)
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def soft_overspeed_scenario() -> Scenario:
    run = start_recording("scenario_soft_overspeed")
    run.at(0.10).start_engine()
    run.when_state("IDLE", by_s=12.0).set_throttle(
        1.0,
        name="set_running_throttle",
        description="Establish stable running operation",
    )
    run.after(5.0, by_s=22.0).inject_sensor_fault(
        SensorChannel.ROTOR_SPEED,
        DriftSensorFault(rate_per_second=8000.0),
        name="inject_speed_drift",
        description="Inject gradual validated speed drift",
    )
    run.when_event(EventType.SOFT_OVERSPEED_ACTIVATED, by_s=32.0).mark(
        "soft overspeed intervention detected",
        name="soft_intervention_detected",
        description="Mark the first soft overspeed intervention",
    )
    run.after(0.25, by_s=32.0).clear_sensor_fault(
        SensorChannel.ROTOR_SPEED,
        name="clear_speed_drift",
        description="Clear drift after soft overspeed intervention",
    )
    run.after(0.0, by_s=32.0).shutdown(
        name="shutdown_after_intervention",
        description="Request shutdown after soft overspeed intervention",
    )
    run.after(1.0, since="clear_speed_drift", by_s=35.0).mark(
        "soft overspeed recovery complete",
        name="soft_overspeed_complete",
        description="Complete recovery evidence window",
    )
    return run.finish(
        scenario_id="SCN-PROT-001",
        name="soft_overspeed",
        description="Validated gradual speed drift into soft overspeed intervention.",
        max_duration_s=36.0,
        end_state="OFF",
        tags=("protection", "overspeed", "soft", "regression"),
        requirements=checks(),
    )


def checks() -> tuple[Requirement, ...]:
    return (
        check(
            "REQ-SOFT-OVERSPEED-EVENT",
            "Soft overspeed intervention shall occur.",
            RequirementCategory.PROTECTION,
            EventObservedRequirementEvaluator(EventType.SOFT_OVERSPEED_ACTIVATED),
        ),
        check(
            "REQ-SOFT-OVERSPEED-FUEL",
            "Overspeed protection shall constrain fuel.",
            RequirementCategory.PROTECTION,
            ProtectionLimiterObservedRequirementEvaluator(
                ProtectionLimiter.OVERSPEED,
                reference_action_id="inject_speed_drift",
            ),
            RequirementCriticality.CRITICAL,
        ),
        check(
            "REQ-SOFT-NO-HARD-CUTOFF",
            "Soft overspeed shall not produce a hard-cutoff event.",
            RequirementCategory.PROTECTION,
            EventNotObservedRequirementEvaluator(EventType.HARD_OVERSPEED_ACTIVATED),
            RequirementCriticality.CRITICAL,
        ),
        check(
            "REQ-SOFT-NO-FAULT",
            "Soft overspeed shall not immediately transition to FAULT.",
            RequirementCategory.PROTECTION,
            EventNotObservedRequirementEvaluator(EventType.AUTOMATIC_FAULT_REQUESTED),
            RequirementCriticality.CRITICAL,
        ),
        check_fuel_bounds("REQ-SOFT"),
    )


if __name__ == "__main__":
    run_case("TC-OVS-001")
