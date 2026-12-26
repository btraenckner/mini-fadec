"""TC-SPD-001 — Throttle-to-speed schedule.

Requirements: FADEC-SPD-001.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.scenarios.definitions import Scenario
from simulation.test_cases.commands import check, run_case, start_recording
from simulation.test_cases.tc_act_001 import check_fuel_bounds
from simulation.verification.evaluators import ThrottleScheduleRequirementEvaluator
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def throttle_schedule_scenario() -> Scenario:
    points = (
        ("throttle_below_minimum", -0.25),
        ("throttle_at_minimum", 0.0),
        ("throttle_mid_range", 0.5),
        ("throttle_at_maximum", 1.0),
        ("throttle_above_maximum", 1.25),
    )
    run = start_recording("scenario_throttle_speed_schedule")
    run.at(0.10).start_engine()
    first_step, first_demand = points[0]
    run.when_state("IDLE", by_s=12.0).set_throttle(
        first_demand,
        name=first_step,
        description="Apply throttle below the normalized range",
    )
    for step, demand in points[1:]:
        run.after(0.25, by_s=14.0).set_throttle(
            demand, name=step, description=f"Apply schedule point {demand:g}"
        )
    run.after(0.25, by_s=15.0).mark(
        "throttle schedule sweep complete",
        name="schedule_complete",
        description="Close the throttle-schedule evidence window",
    )
    return run.finish(
        scenario_id="SCN-SPD-001",
        name="throttle_speed_schedule",
        description="Apply below-range, endpoint, intermediate, and above-range throttle demands through the application boundary.",
        max_duration_s=16.0,
        end_state="RUNNING",
        tags=("speed-control", "schedule", "clamping", "regression"),
        requirements=checks(points),
    )


def checks(points: tuple[tuple[str, float], ...]) -> tuple[Requirement, ...]:
    return (
        check(
            "REQ-SPD-THROTTLE-SCHEDULE",
            "Throttle shall clamp and map linearly to scheduled speed.",
            RequirementCategory.SIGNAL_LIMIT,
            ThrottleScheduleRequirementEvaluator(points),
            RequirementCriticality.MAJOR,
        ),
        check_fuel_bounds("REQ-SPD-SCHEDULE"),
    )


if __name__ == "__main__":
    run_case("TC-SPD-001")
