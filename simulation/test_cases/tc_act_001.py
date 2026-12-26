"""TC-ACT-001 — Fuel-command bounds.

Requirements: FADEC-ACT-001.
Shared commands: tc_ops_001.py, tc_spd_002.py, tc_dec_001.py, tc_sens_002.py, tc_sens_003.py, tc_ovs_001.py, tc_ovs_002.py.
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


def check_fuel_bounds(prefix: str) -> Requirement:
    return check(
        f"{prefix}-FUEL-BOUNDS",
        "Final fuel command shall remain within [0.0, 1.0].",
        RequirementCategory.ACTUATOR_SAFETY,
        ActuatorInvariantRequirementEvaluator(ActuatorInvariant.FUEL_BOUNDED),
        RequirementCriticality.CRITICAL,
    )


if __name__ == "__main__":
    run_case("TC-ACT-001")
