"""TC-PROT-001 — Protection arbitration.

Requirements: FADEC-PROT-001.
Shared commands: tc_ovs_002.py, tc_egt_001.py.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.test_cases.commands import check, run_case
from simulation.verification.evaluators import ProtectionArbitrationRequirementEvaluator
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def check_hard_cutoff() -> Requirement:
    return check(
        "REQ-HARD-ARBITRATION-CUTOFF",
        "Hard cutoff shall override every nonzero fuel limit.",
        RequirementCategory.LOGICAL_INVARIANT,
        ProtectionArbitrationRequirementEvaluator(
            reference_action_id="inject_speed_drift",
            require_hard_cutoff=True,
        ),
        RequirementCriticality.CRITICAL,
    )


def check_concurrent_limits() -> Requirement:
    return check(
        "REQ-PROT-ARBITRATION-CONCURRENT",
        "Concurrent protection limits shall retain the safest fuel command.",
        RequirementCategory.LOGICAL_INVARIANT,
        ProtectionArbitrationRequirementEvaluator(
            reference_action_id="large_throttle_step",
            require_concurrent_limits=True,
        ),
        RequirementCriticality.CRITICAL,
    )


if __name__ == "__main__":
    run_case("TC-PROT-001")
