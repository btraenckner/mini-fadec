"""Resolve controlled profile and stimulus inputs before any action runs."""

from dataclasses import replace

from simulation.configuration.fadec_calibration import FadecCalibration
from simulation.scenarios.actions import SetThrottleAction
from simulation.scenarios.definitions import Scenario
from simulation.verification.evaluators import (
    AccelerationLimitRequirementEvaluator,
    EgtLimitFuelCutoffRequirementEvaluator,
    NumericSignal,
    OvershootRequirementEvaluator,
    SettlingTimeRequirementEvaluator,
)


def bind_criteria(
    scenario: Scenario,
    calibration: FadecCalibration,
    protection_period_s: float,
) -> Scenario:
    """Persist resolved acceptance inputs with the executed scenario."""
    schedule = calibration.speed_schedule
    steps = {
        a.action_id: min(1.0, max(0.0, a.throttle_demand))
        for a in scenario.actions
        if isinstance(a, SetThrottleAction)
    }
    resolved = []
    for requirement in scenario.requirements:
        evaluator = requirement.evaluator
        if (
            isinstance(
                evaluator,
                (OvershootRequirementEvaluator, SettlingTimeRequirementEvaluator),
            )
            and evaluator.target_signal == NumericSignal.SPEED_SETPOINT_RPM
            and evaluator.reference_action_id in steps
        ):
            # SPD-002/003 measure tracking of the configured command. SPD-001
            # independently checks that command against the installed engine.
            target = schedule.idle_speed_rpm + steps[evaluator.reference_action_id] * (
                schedule.maximum_speed_rpm - schedule.idle_speed_rpm
            )
            evaluator = replace(evaluator, target=target, target_signal=None)
        elif isinstance(evaluator, EgtLimitFuelCutoffRequirementEvaluator):
            evaluator = replace(
                evaluator,
                maximum_response_time_s=min(
                    protection_period_s, evaluator.maximum_response_time_s
                ),
            )
        elif (
            isinstance(evaluator, AccelerationLimitRequirementEvaluator)
            and requirement.requirement_id == "REQ-TRANSIENT-ACCEL-LIMIT"
        ):
            evaluator = replace(
                evaluator,
                maximum_acceleration_rpm_per_s=(
                    calibration.fuel_protection.acceleration.hard_acceleration_limit_rpm_per_s
                ),
            )
        resolved.append(replace(requirement, evaluator=evaluator))
    return replace(scenario, requirements=tuple(resolved))
