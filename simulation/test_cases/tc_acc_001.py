"""TC-ACC-001 — Rotor-acceleration limiting.

Requirements: FADEC-ACC-001.
Shared commands: tc_spd_002.py.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.protection.types import ProtectionLimiter
from simulation.telemetry.events import EventType
from simulation.test_cases.commands import check, run_case
from simulation.verification.evaluators import (
    AccelerationLimitRequirementEvaluator,
    EventObservedRequirementEvaluator,
    ProtectionLimiterObservedRequirementEvaluator,
)
from simulation.verification.requirements import Requirement, RequirementCategory


def acceleration_checks() -> tuple[Requirement, ...]:
    return (
        check(
            "REQ-TRANSIENT-ACCEL-LIMITER",
            "Acceleration limiting shall constrain a large throttle step.",
            RequirementCategory.PROTECTION,
            ProtectionLimiterObservedRequirementEvaluator(
                ProtectionLimiter.ACCELERATION,
                reference_action_id="large_throttle_step",
            ),
        ),
        check(
            "REQ-TRANSIENT-ACCEL-EVENT",
            "Acceleration limiter activation shall be recorded.",
            RequirementCategory.PROTECTION,
            EventObservedRequirementEvaluator(EventType.LIMITER_ACTIVATED),
        ),
        check(
            "REQ-TRANSIENT-ACCEL-LIMIT",
            "Estimated acceleration shall remain within the calibrated hard limit plus 2,500 rpm/s.",
            RequirementCategory.TRANSIENT,
            AccelerationLimitRequirementEvaluator(
                maximum_acceleration_rpm_per_s=20_000.0,
                tolerance_rpm_per_s=2_500.0,
                reference_action_id="large_throttle_step",
            ),
        ),
    )


if __name__ == "__main__":
    run_case("TC-ACC-001")
