"""TC-SCH-001 — Scheduler release integrity.

Requirements: FADEC-SCH-001.
Shared commands: tc_ops_001.py, tc_spd_002.py, tc_sens_002.py.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from dataclasses import replace

from simulation.scenarios.definitions import Scenario
from simulation.test_cases.commands import check, run_case
from simulation.test_cases.tc_ops_001 import normal_lifecycle_scenario
from simulation.test_cases.tc_sch_002 import scheduler_order_checks
from simulation.test_cases.tc_sens_002 import rpm_sensor_dropout_scenario
from simulation.test_cases.tc_spd_002 import large_throttle_step_scenario
from simulation.validation.sensor_validation import ChannelHealth
from simulation.verification.evaluators import (
    FaultResponseTimeRequirementEvaluator,
    NoMissedSchedulerReleaseRequirementEvaluator,
    SchedulerPresetRequirementEvaluator,
)
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def single_rate_reference_lifecycle_scenario() -> Scenario:
    """Return the single-rate behavioral reference lifecycle."""

    return with_scheduler(
        normal_lifecycle_scenario(),
        scenario_id="SCN-SCHED-001",
        name="single_rate_reference_lifecycle",
        description=(
            "Normal lifecycle under the mandatory single-rate reference preset."
        ),
        preset_name="single-rate",
    )


def nominal_multirate_lifecycle_scenario() -> Scenario:
    """Return the nominal multi-rate lifecycle regression."""

    return with_scheduler(
        normal_lifecycle_scenario(),
        scenario_id="SCN-SCHED-002",
        name="nominal_multirate_lifecycle",
        description=(
            "Normal lifecycle under the nominal deterministic multi-rate preset."
        ),
        preset_name="nominal-multirate",
    )


def nominal_multirate_throttle_transient_scenario() -> Scenario:
    """Return the nominal large-throttle multi-rate transient."""

    return with_scheduler(
        large_throttle_step_scenario(),
        scenario_id="SCN-SCHED-003",
        name="nominal_multirate_throttle_transient",
        description=("Large throttle transient under nominal multi-rate scheduling."),
        preset_name="nominal-multirate",
    )


def nominal_multirate_sensor_fault_scenario() -> Scenario:
    """Return the nominal RPM-dropout timing-response regression."""

    response_bound_s = 0.040
    derived_bound = check(
        "REQ-SCHED-004-DERIVED-FAULT-BOUND",
        (
            "RPM dropout shall reach FAULT within the 40 ms derived "
            "multi-rate response bound."
        ),
        RequirementCategory.SCHEDULER_TIMING,
        FaultResponseTimeRequirementEvaluator(
            "inject_dropout",
            maximum_response_time_s=response_bound_s,
            required_health=ChannelHealth.INVALID,
            health_signal="rotor_speed",
        ),
        RequirementCriticality.CRITICAL,
    )
    return with_scheduler(
        rpm_sensor_dropout_scenario(),
        scenario_id="SCN-SCHED-004",
        name="nominal_multirate_rpm_dropout",
        description=(
            "RPM dropout response under nominal scheduling. The 40 ms bound "
            "is 5 ms sensor delay + 5 ms validation delay + 5 ms protection "
            "delay + 20 ms state-machine delay + 5 ms tolerance."
        ),
        preset_name="nominal-multirate",
        additional_requirements=(derived_bound,),
    )


def with_scheduler(
    source: Scenario,
    *,
    scenario_id: str,
    name: str,
    description: str,
    preset_name: str,
    experimental: bool = False,
    additional_requirements: tuple[Requirement, ...] = (),
) -> Scenario:
    """Create an explicit timing variant without mutating its source."""

    overrides = dict(source.configuration_overrides)
    overrides["scheduler_preset"] = preset_name
    classification = "experimental" if experimental else "regression"
    return replace(
        source,
        scenario_id=scenario_id,
        name=name,
        description=description,
        requirements=(
            source.requirements
            + _scheduler_requirements(
                f"REQ-{scenario_id.removeprefix('SCN-')}",
                preset_name,
            )
            + additional_requirements
        ),
        tags=tuple(
            dict.fromkeys(
                (
                    *(
                        tag
                        for tag in source.tags
                        if not experimental or tag != "regression"
                    ),
                    "scheduler",
                    "multirate",
                    classification,
                )
            )
        ),
        recording=replace(
            source.recording,
            run_name=f"scenario_{name}",
        ),
        configuration_overrides=tuple(overrides.items()),
    )


def _scheduler_requirements(prefix: str, preset_name: str) -> tuple[Requirement, ...]:
    return (
        check(
            f"{prefix}-PRESET",
            f"The scenario shall use the {preset_name} scheduler preset.",
            RequirementCategory.SCHEDULER_TIMING,
            SchedulerPresetRequirementEvaluator(preset_name),
            RequirementCriticality.CRITICAL,
        ),
        check(
            f"{prefix}-NO-MISSED-RELEASES",
            "No logical scheduler release shall be missed.",
            RequirementCategory.SCHEDULER_TIMING,
            NoMissedSchedulerReleaseRequirementEvaluator(),
            RequirementCriticality.CRITICAL,
        ),
        *scheduler_order_checks(prefix, preset_name),
    )


if __name__ == "__main__":
    run_case("TC-SCH-001")
