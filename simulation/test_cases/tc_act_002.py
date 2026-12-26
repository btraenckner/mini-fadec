"""TC-ACT-002 — Safe-state fuel cutoff.

Requirements: FADEC-ACT-002.
Shared commands: tc_ops_001.py, tc_ovs_002.py.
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
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def check_off_fuel() -> Requirement:
    return check(
        "REQ-NORMAL-OFF-FUEL",
        "Fuel shall be zero while the engine is OFF.",
        RequirementCategory.ACTUATOR_SAFETY,
        ActuatorInvariantRequirementEvaluator(ActuatorInvariant.FUEL_ZERO_IN_OFF),
        RequirementCriticality.CRITICAL,
    )


def check_fault_fuel() -> Requirement:
    return check(
        "REQ-HARD-FAULT-FUEL",
        "Fuel shall remain zero in FAULT.",
        RequirementCategory.ACTUATOR_SAFETY,
        ActuatorInvariantRequirementEvaluator(ActuatorInvariant.FUEL_ZERO_IN_FAULT),
        RequirementCriticality.CRITICAL,
    )


if __name__ == "__main__":
    run_case("TC-ACT-002")
