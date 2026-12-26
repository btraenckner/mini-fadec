"""TC-OPS-002 — Normal shutdown.

Requirements: FADEC-OPS-003.
Shared commands: tc_ops_001.py, tc_dec_001.py.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.operation.engine_state import EngineOperatingState
from simulation.test_cases.commands import check, run_case
from simulation.verification.evaluators import (
    StateReachedWithinRequirementEvaluator,
)
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def check_shutdown_time(
    check_id: str,
    description: str,
    *,
    criticality: RequirementCriticality = RequirementCriticality.CRITICAL,
) -> Requirement:
    return check(
        check_id,
        description,
        RequirementCategory.STATE_TIMING,
        StateReachedWithinRequirementEvaluator(
            EngineOperatingState.OFF, "shutdown", maximum_elapsed_s=8.0
        ),
        criticality,
    )


if __name__ == "__main__":
    run_case("TC-OPS-002")
