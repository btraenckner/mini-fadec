"""TC-START-001 — Hot-start protection.

Requirements: FADEC-START-001.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.protection.types import ProtectionLimiter
from simulation.scenarios.conditions import ValidatedEgtAtMaximumCondition
from simulation.scenarios.definitions import Scenario
from simulation.sensors.fault_injection import DriftSensorFault, SensorChannel
from simulation.test_cases.commands import check, run_case, start_recording
from simulation.test_cases.tc_act_001 import check_fuel_bounds
from simulation.verification.evaluators import (
    EgtLimitFuelCutoffRequirementEvaluator,
    ProtectionLimiterObservedRequirementEvaluator,
)
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def hot_start_protection_scenario() -> Scenario:
    run = start_recording("scenario_hot_start_protection")
    run.at(0.0).block_fuel_delivery(
        description="Prevent the plant from completing light-off"
    )
    run.at(0.10).start_engine()
    run.when_state("IGNITION", by_s=4.0).inject_sensor_fault(
        SensorChannel.EXHAUST_TEMPERATURE,
        DriftSensorFault(rate_per_second=400.0),
        name="inject_egt_drift",
        description="Sweep validated EGT to the transient limit",
    )
    run.when(ValidatedEgtAtMaximumCondition(), by_s=7.0).mark(
        "hot-start EGT maximum reached",
        name="egt_maximum_reached",
        description="Close the hot-start cutoff evidence window",
    )
    return run.finish(
        scenario_id="SCN-START-001",
        name="hot_start_protection",
        description="Prevent physical fuel delivery during IGNITION while a controlled valid EGT drift reaches the configured transient limit.",
        max_duration_s=8.0,
        end_state="IGNITION",
        tags=("start", "hot-start", "protection", "regression"),
        requirements=checks(),
    )


def checks() -> tuple[Requirement, ...]:
    return (
        check(
            "REQ-START-HOT-FUEL-CUTOFF",
            "Fuel shall reach zero at the start EGT maximum.",
            RequirementCategory.PROTECTION,
            EgtLimitFuelCutoffRequirementEvaluator("inject_egt_drift"),
            RequirementCriticality.CRITICAL,
        ),
        check(
            "REQ-START-HOT-EGT-LIMITER",
            "EGT protection shall constrain the constant start fuel request.",
            RequirementCategory.PROTECTION,
            ProtectionLimiterObservedRequirementEvaluator(
                ProtectionLimiter.EGT,
                reference_action_id="inject_egt_drift",
            ),
            RequirementCriticality.CRITICAL,
        ),
        check_fuel_bounds("REQ-START-HOT"),
    )


if __name__ == "__main__":
    run_case("TC-START-001")
