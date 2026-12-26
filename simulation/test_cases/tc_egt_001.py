"""TC-EGT-001 — EGT fuel-limiter characteristic.

Requirements: FADEC-EGT-001.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.protection.types import ProtectionDiagnosticReason
from simulation.scenarios.conditions import (
    ProtectionReasonActiveCondition,
    ValidatedEgtAtMaximumCondition,
)
from simulation.scenarios.definitions import Scenario
from simulation.sensors.fault_injection import DriftSensorFault, SensorChannel
from simulation.test_cases.commands import check, run_case, start_recording
from simulation.test_cases.tc_act_001 import check_fuel_bounds
from simulation.test_cases.tc_prot_001 import check_concurrent_limits
from simulation.verification.evaluators import (
    EgtLimiterCharacteristicRequirementEvaluator,
)
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def egt_limiter_arbitration_scenario() -> Scenario:
    run = start_recording("scenario_egt_limiter_arbitration")
    run.at(0.10).start_engine()
    run.when_state("IDLE", by_s=12.0).set_throttle(
        0.85,
        name="large_throttle_step",
        description="Apply a large acceleration demand",
    )
    run.after(0.0, by_s=12.5).inject_sensor_fault(
        SensorChannel.EXHAUST_TEMPERATURE,
        DriftSensorFault(rate_per_second=600.0),
        name="inject_egt_drift",
        description="Sweep EGT through its intervention region",
    )
    run.when(
        ProtectionReasonActiveCondition(ProtectionDiagnosticReason.EGT_LIMITING),
        ProtectionReasonActiveCondition(
            ProtectionDiagnosticReason.ACCELERATION_LIMITING
        ),
        by_s=14.0,
    ).mark(
        "concurrent EGT and acceleration limits observed",
        name="concurrent_limits_observed",
        description="Mark concurrent EGT and acceleration constraints",
    )
    run.when(ValidatedEgtAtMaximumCondition(), by_s=14.5).mark(
        "EGT limiter sweep reached maximum",
        name="egt_maximum_reached",
        description="Mark the end of the EGT sweep",
    )
    return run.finish(
        scenario_id="SCN-PROT-003",
        name="egt_limiter_arbitration",
        description="Apply a large throttle step and controlled valid EGT drift so EGT and acceleration limits overlap at the centralized arbiter.",
        max_duration_s=16.0,
        end_state="RUNNING",
        tags=("protection", "egt", "arbitration", "regression"),
        requirements=checks(),
    )


def checks() -> tuple[Requirement, ...]:
    return (
        check(
            "REQ-EGT-LIMITER-CHARACTERISTIC",
            "EGT fuel restriction shall increase through intervention.",
            RequirementCategory.PROTECTION,
            EgtLimiterCharacteristicRequirementEvaluator(
                reference_action_id="inject_egt_drift",
                end_action_id="egt_maximum_reached",
            ),
            RequirementCriticality.CRITICAL,
        ),
        check_concurrent_limits(),
        check_fuel_bounds("REQ-EGT-ARBITRATION"),
    )


if __name__ == "__main__":
    run_case("TC-EGT-001")
