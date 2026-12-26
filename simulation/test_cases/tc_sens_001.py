"""TC-SENS-001 — No plant-truth fallback.

Requirements: FADEC-SENS-001.
Shared commands: tc_sens_002.py, tc_sens_003.py.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.sensors.fault_injection import SensorChannel
from simulation.test_cases.commands import check, run_case
from simulation.verification.evaluators import NoTruthFallbackRequirementEvaluator
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def check_no_truth_fallback(channel: SensorChannel) -> Requirement:
    return check(
        f"REQ-{channel.value.upper()}-NO-TRUTH-FALLBACK",
        "Unavailable sensor data shall not be replaced by engine truth.",
        RequirementCategory.LOGICAL_INVARIANT,
        NoTruthFallbackRequirementEvaluator(channel, "inject_dropout"),
        RequirementCriticality.CRITICAL,
    )


if __name__ == "__main__":
    run_case("TC-SENS-001")
