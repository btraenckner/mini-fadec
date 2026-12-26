"""TC-ENV-001 — Ambient operating-envelope campaign.

Requirements: FADEC-ENV-001.
Shared commands: tc_ops_001.py.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from dataclasses import replace

from simulation.scenarios.definitions import Scenario
from simulation.test_cases.commands import check, run_case
from simulation.test_cases.tc_ops_001 import normal_lifecycle_scenario
from simulation.verification.evaluators import (
    AmbientConditionRequirementEvaluator,
)
from simulation.verification.requirements import (
    RequirementCategory,
    RequirementCriticality,
)


def ambient_scenarios() -> tuple[Scenario, ...]:
    return (
        ambient_challenge_scenario(
            normal_lifecycle_scenario(),
            scenario_id="SCN-ENV-001",
            name="low_ambient_lifecycle",
            temperature_c=-20.0,
            pressure_pa=80_000.0,
        ),
        ambient_challenge_scenario(
            normal_lifecycle_scenario(),
            scenario_id="SCN-ENV-002",
            name="nominal_ambient_lifecycle",
            temperature_c=15.0,
            pressure_pa=101_325.0,
        ),
        ambient_challenge_scenario(
            normal_lifecycle_scenario(),
            scenario_id="SCN-ENV-003",
            name="high_ambient_lifecycle",
            temperature_c=40.0,
            pressure_pa=105_000.0,
        ),
    )


def ambient_challenge_scenario(
    source: Scenario,
    *,
    scenario_id: str,
    name: str,
    temperature_c: float,
    pressure_pa: float,
) -> Scenario:
    """Create a controlled SIL ambient point without claiming plant fidelity."""

    overrides = dict(source.configuration_overrides)
    overrides.update(
        ambient_temperature_c=temperature_c,
        ambient_pressure_pa=pressure_pa,
    )
    return replace(
        source,
        scenario_id=scenario_id,
        name=name,
        description=(
            f"Controlled SIL ambient challenge at {temperature_c:g} °C and "
            f"{pressure_pa:g} Pa using the normal lifecycle. The reference "
            "plant does not yet model physical ambient sensitivity."
        ),
        requirements=(
            *source.requirements,
            check(
                f"REQ-{scenario_id.removeprefix('SCN-')}-AMBIENT",
                "Ambient inputs shall remain controlled with bounded finite behavior.",
                RequirementCategory.LOGICAL_INVARIANT,
                AmbientConditionRequirementEvaluator(
                    expected_temperature_c=temperature_c,
                    expected_pressure_pa=pressure_pa,
                ),
                RequirementCriticality.CRITICAL,
            ),
        ),
        tags=tuple(dict.fromkeys((*source.tags, "ambient", "sil-challenge"))),
        recording=replace(source.recording, run_name=f"scenario_{name}"),
        configuration_overrides=tuple(overrides.items()),
    )


if __name__ == "__main__":
    run_case("TC-ENV-001")
