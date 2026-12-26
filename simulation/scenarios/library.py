"""Explicit deterministic regression-scenario library."""

from dataclasses import replace

from simulation.operation.engine_state import EngineOperatingState
from simulation.scenarios.actions import (
    AddMarkerAction,
    SetThrottleAction,
    StartEngineAction,
)
from simulation.scenarios.conditions import (
    ElapsedAfterActionCondition,
    EngineStateEqualsCondition,
)
from simulation.scenarios.definitions import RecordingConfiguration, Scenario
from simulation.scenarios.requirement_scenarios import (
    ambient_challenge_scenario as ambient_challenge_scenario,
)
from simulation.scenarios.requirement_scenarios import (
    egt_limiter_arbitration_scenario,
    fault_reset_interlock_scenario,
    hot_start_protection_scenario,
    hung_start_timeout_scenario,
    sensor_fault_matrix_scenario,
    throttle_schedule_scenario,
)
from simulation.scenarios.triggers import AtTimeTrigger, WhenConditionTrigger
from simulation.sensors.fault_injection import (
    SensorChannel,
)
from simulation.test_cases.commands import check
from simulation.test_cases.tc_act_001 import check_fuel_bounds
from simulation.test_cases.tc_dec_001 import rapid_throttle_reduction_scenario
from simulation.test_cases.tc_env_001 import ambient_scenarios
from simulation.test_cases.tc_ops_001 import normal_lifecycle_scenario
from simulation.test_cases.tc_ovs_001 import soft_overspeed_scenario
from simulation.test_cases.tc_ovs_002 import hard_overspeed_scenario
from simulation.test_cases.tc_sch_001 import (
    nominal_multirate_lifecycle_scenario,
    nominal_multirate_sensor_fault_scenario,
    nominal_multirate_throttle_transient_scenario,
    single_rate_reference_lifecycle_scenario,
    with_scheduler,
)
from simulation.test_cases.tc_sens_002 import rpm_sensor_dropout_scenario
from simulation.test_cases.tc_sens_003 import egt_sensor_dropout_scenario
from simulation.test_cases.tc_spd_002 import large_throttle_step_scenario
from simulation.verification.evaluators import (
    FinitePlantSignalsRequirementEvaluator,
    PathSimFuelLagRequirementEvaluator,
    PlantModelRequirementEvaluator,
    PlantTimeSynchronizationRequirementEvaluator,
    StateReachedRequirementEvaluator,
    StateReachedWithinRequirementEvaluator,
)
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def slow_controller_sensitivity_scenario() -> Scenario:
    """Return the explicitly experimental slow-controller transient."""

    return with_scheduler(
        large_throttle_step_scenario(),
        scenario_id="SCN-SCHED-005",
        name="slow_controller_sensitivity",
        description=(
            "Experimental stability and settling sensitivity with a 50 ms "
            "controller period; requirements intentionally remain unchanged."
        ),
        preset_name="slow-controller",
        experimental=True,
    )


def slow_sensor_sensitivity_scenario() -> Scenario:
    """Return the explicitly experimental slow-sensor fault response."""

    scenario = with_scheduler(
        rpm_sensor_dropout_scenario(),
        scenario_id="SCN-SCHED-006",
        name="slow_sensor_sensitivity",
        description=(
            "Experimental dropout and stale-data sensitivity with 20 ms "
            "sensor and validation periods. The unchanged 10 ms cutoff "
            "requirement is expected to fail and demonstrate degraded latency."
        ),
        preset_name="slow-sensors",
        experimental=True,
    )
    return replace(
        scenario,
        tags=(*scenario.tags, "expected-failure"),
    )


def _pathsim_requirements(
    prefix: str,
    *,
    require_fuel_lag: bool = False,
) -> tuple[Requirement, ...]:
    requirements = (
        check(
            f"{prefix}-MODEL",
            "The selected plant shall be the PathSim nonlinear grey-box v1.",
            RequirementCategory.LOGICAL_INVARIANT,
            PlantModelRequirementEvaluator("pathsim_greybox_v1"),
            RequirementCriticality.CRITICAL,
        ),
        check(
            f"{prefix}-FINITE",
            "Development-plant outputs shall remain finite and non-negative.",
            RequirementCategory.LOGICAL_INVARIANT,
            FinitePlantSignalsRequirementEvaluator(),
            RequirementCriticality.CRITICAL,
        ),
        check(
            f"{prefix}-TIME",
            "PathSim and scheduler plant time shall remain synchronized.",
            RequirementCategory.SCHEDULER_TIMING,
            PlantTimeSynchronizationRequirementEvaluator(),
            RequirementCriticality.CRITICAL,
        ),
        check_fuel_bounds(prefix),
    )
    if require_fuel_lag:
        requirements += (
            check(
                f"{prefix}-FUEL-LAG",
                "Effective fuel shall lag an increasing applied fuel command.",
                RequirementCategory.TRANSIENT,
                PathSimFuelLagRequirementEvaluator(),
            ),
        )
    return requirements


def pathsim_smoke_scenario() -> Scenario:
    """Return the mandatory short PathSim construction and stepping smoke run."""

    return Scenario(
        scenario_id="SCN-PLANT-PS-001",
        name="pathsim_smoke",
        description=(
            "Short PathSim plant run verifying finite outputs and exact scheduler "
            "time advancement."
        ),
        max_duration_s=3.0,
        actions=(
            StartEngineAction(
                action_id="start",
                description="Apply the normal startup request",
                trigger=AtTimeTrigger(0.10),
            ),
            AddMarkerAction(
                action_id="smoke_complete",
                description="Close the deterministic smoke evidence window",
                trigger=AtTimeTrigger(2.0),
                marker_text="PathSim smoke interval complete",
            ),
        ),
        requirements=_pathsim_requirements("REQ-PLANT-PS-001"),
        tags=("pathsim", "plant", "smoke", "development"),
        recording=RecordingConfiguration(run_name="pathsim_smoke"),
    )


def pathsim_startup_lifecycle_scenario() -> Scenario:
    """Return a broad provisional startup lifecycle for the first-draft model."""

    return Scenario(
        scenario_id="SCN-PLANT-PS-002",
        name="pathsim_startup_lifecycle",
        description=(
            "Provisional OFF-to-IDLE development lifecycle using unvalidated "
            "PathSim parameters."
        ),
        max_duration_s=15.0,
        actions=(
            StartEngineAction(
                action_id="start",
                description="Request normal engine startup",
                trigger=AtTimeTrigger(0.10),
            ),
            AddMarkerAction(
                action_id="idle_reached",
                description="Mark provisional PathSim idle entry",
                trigger=WhenConditionTrigger(
                    EngineStateEqualsCondition(EngineOperatingState.IDLE),
                    timeout_s=14.0,
                ),
                marker_text="PathSim provisional idle reached",
            ),
        ),
        requirements=(
            *_pathsim_requirements(
                "REQ-PLANT-PS-002",
                require_fuel_lag=True,
            ),
            check(
                "REQ-PLANT-PS-002-IDLE",
                "The provisional model shall reach IDLE within 13 seconds.",
                RequirementCategory.STATE_TIMING,
                StateReachedWithinRequirementEvaluator(
                    EngineOperatingState.IDLE,
                    reference_action_id="start",
                    maximum_elapsed_s=13.0,
                ),
            ),
        ),
        tags=("pathsim", "plant", "development", "lifecycle"),
        recording=RecordingConfiguration(run_name="pathsim_startup_lifecycle"),
        expected_terminal_condition=EngineStateEqualsCondition(
            EngineOperatingState.IDLE
        ),
    )


def pathsim_fuel_step_scenario() -> Scenario:
    """Return a controlled deterministic PathSim fuel/throttle transient."""

    return Scenario(
        scenario_id="SCN-PLANT-PS-003",
        name="pathsim_fuel_step",
        description=(
            "Normal-path throttle step exposing nonlinear spool, fuel-lag, "
            "thermal, and thrust behavior."
        ),
        max_duration_s=20.0,
        actions=(
            StartEngineAction(
                action_id="start",
                description="Request normal engine startup",
                trigger=AtTimeTrigger(0.10),
            ),
            SetThrottleAction(
                action_id="fuel_step",
                description="Apply a moderate deterministic throttle step",
                trigger=WhenConditionTrigger(
                    EngineStateEqualsCondition(EngineOperatingState.IDLE),
                    timeout_s=14.0,
                ),
                throttle_demand=0.60,
            ),
            AddMarkerAction(
                action_id="step_complete",
                description="Close the nonlinear response evidence window",
                trigger=WhenConditionTrigger(
                    ElapsedAfterActionCondition("fuel_step", 4.0),
                    timeout_s=19.0,
                ),
                marker_text="PathSim fuel-step interval complete",
            ),
        ),
        requirements=(
            *_pathsim_requirements(
                "REQ-PLANT-PS-003",
                require_fuel_lag=True,
            ),
            check(
                "REQ-PLANT-PS-003-RUNNING",
                "The throttle step shall enter RUNNING state.",
                RequirementCategory.STATE_SEQUENCE,
                StateReachedRequirementEvaluator(
                    EngineOperatingState.RUNNING,
                    after_action_id="fuel_step",
                ),
            ),
        ),
        tags=("pathsim", "plant", "development", "transient"),
        recording=RecordingConfiguration(run_name="pathsim_fuel_step"),
    )


REGRESSION_SCENARIOS = (
    normal_lifecycle_scenario(),
    large_throttle_step_scenario(),
    rapid_throttle_reduction_scenario(),
    rpm_sensor_dropout_scenario(),
    egt_sensor_dropout_scenario(),
    soft_overspeed_scenario(),
    hard_overspeed_scenario(),
    single_rate_reference_lifecycle_scenario(),
    nominal_multirate_lifecycle_scenario(),
    nominal_multirate_throttle_transient_scenario(),
    nominal_multirate_sensor_fault_scenario(),
    fault_reset_interlock_scenario(),
    hot_start_protection_scenario(),
    hung_start_timeout_scenario(),
    throttle_schedule_scenario(),
    egt_limiter_arbitration_scenario(),
    sensor_fault_matrix_scenario(SensorChannel.ROTOR_SPEED),
    sensor_fault_matrix_scenario(SensorChannel.EXHAUST_TEMPERATURE),
)

EXPERIMENTAL_SCENARIOS = (
    slow_controller_sensitivity_scenario(),
    slow_sensor_sensitivity_scenario(),
)

PATHSIM_SCENARIOS = (
    pathsim_smoke_scenario(),
    pathsim_startup_lifecycle_scenario(),
    pathsim_fuel_step_scenario(),
)

ENVIRONMENT_SCENARIOS = ambient_scenarios()


def list_scenarios() -> tuple[Scenario, ...]:
    """Return mandatory regression scenarios in deterministic order."""

    return REGRESSION_SCENARIOS


def list_all_scenarios() -> tuple[Scenario, ...]:
    """Return mandatory and explicitly experimental scenarios."""

    return (
        REGRESSION_SCENARIOS
        + EXPERIMENTAL_SCENARIOS
        + PATHSIM_SCENARIOS
        + ENVIRONMENT_SCENARIOS
    )


def list_environment_scenarios() -> tuple[Scenario, ...]:
    """Return controlled SIL ambient challenges with explicit fidelity limits."""

    return ENVIRONMENT_SCENARIOS


def list_pathsim_scenarios() -> tuple[Scenario, ...]:
    """Return the isolated PathSim smoke and development scenario group."""

    return PATHSIM_SCENARIOS


def get_scenario(identifier: str) -> Scenario:
    """Look up one scenario by stable ID or human-readable name."""

    normalized = identifier.strip().lower()
    for scenario in list_all_scenarios():
        if normalized in {scenario.scenario_id.lower(), scenario.name.lower()}:
            return scenario
    raise KeyError(f"unknown scenario: {identifier}")
