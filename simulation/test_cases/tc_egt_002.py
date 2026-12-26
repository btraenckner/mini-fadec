"""TC-EGT-002 — System transient EGT limit.

Requirements: FADEC-EGT-002.
Shared commands: tc_ops_001.py, tc_spd_002.py, tc_dec_001.py.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.test_cases.commands import check, run_case
from simulation.verification.evaluators import (
    TrueEgtWithinConfiguredLimitRequirementEvaluator,
)
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def check_exhaust_temperature(prefix: str, *, after: str | None = None) -> Requirement:
    return check(
        f"{prefix}-TRUE-EGT-LIMIT",
        "True EGT shall remain below the configured transient limit.",
        RequirementCategory.SIGNAL_LIMIT,
        TrueEgtWithinConfiguredLimitRequirementEvaluator(reference_action_id=after),
        RequirementCriticality.CRITICAL,
    )


if __name__ == "__main__":
    run_case("TC-EGT-002")
