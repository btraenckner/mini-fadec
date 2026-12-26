"""TC-SCH-002 — Scheduler order and execution counts.

Requirements: FADEC-SCH-002.
Shared commands: tc_sch_001.py.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.scheduling.presets import get_scheduler_preset
from simulation.test_cases.commands import check, run_case
from simulation.verification.evaluators import (
    DeterministicTaskOrderRequirementEvaluator,
    TaskExecutionCountRequirementEvaluator,
    TaskExecutionRatioRequirementEvaluator,
)
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def scheduler_order_checks(prefix: str, preset_name: str) -> tuple[Requirement, ...]:
    config = get_scheduler_preset(preset_name)
    sensor_task = config.task("sensor")
    controller_task = config.task("controller")
    return (
        check(
            f"{prefix}-SENSOR-COUNT",
            "Sensor executions shall match their exact integer release count.",
            RequirementCategory.SCHEDULER_TIMING,
            TaskExecutionCountRequirementEvaluator(
                "sensor",
                sensor_task.period_ticks,
                sensor_task.phase_offset_ticks,
            ),
        ),
        check(
            f"{prefix}-CONTROL-SENSOR-RATIO",
            "Controller and sensor counts shall match configured task rates.",
            RequirementCategory.SCHEDULER_TIMING,
            TaskExecutionRatioRequirementEvaluator(
                "controller",
                controller_task.period_ticks,
                "sensor",
                sensor_task.period_ticks,
            ),
        ),
        check(
            f"{prefix}-ORDER",
            "Same-tick tasks shall follow explicit deterministic priority.",
            RequirementCategory.SCHEDULER_TIMING,
            DeterministicTaskOrderRequirementEvaluator(),
            RequirementCriticality.CRITICAL,
        ),
    )


if __name__ == "__main__":
    run_case("TC-SCH-002")
