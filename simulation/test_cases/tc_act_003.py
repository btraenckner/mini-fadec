"""TC-ACT-003 — Starter disengagement.

Requirements: FADEC-ACT-003.
Shared commands: tc_ops_001.py.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.test_cases.commands import check, run_case
from simulation.verification.evaluators import (
    ActuatorInvariant,
    ActuatorInvariantRequirementEvaluator,
)
from simulation.verification.requirements import Requirement, RequirementCategory


def check_starter_disengaged() -> Requirement:
    return check(
        "REQ-NORMAL-RUNNING-STARTER",
        "Starter shall be inactive while the engine is RUNNING.",
        RequirementCategory.ACTUATOR_SAFETY,
        ActuatorInvariantRequirementEvaluator(
            ActuatorInvariant.STARTER_INACTIVE_IN_RUNNING
        ),
    )


if __name__ == "__main__":
    run_case("TC-ACT-003")
