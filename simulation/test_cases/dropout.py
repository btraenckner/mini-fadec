"""Common criteria for rotor-speed and exhaust-temperature dropouts."""

from simulation.sensors.fault_injection import SensorChannel
from simulation.telemetry.events import EventType
from simulation.test_cases.commands import check
from simulation.test_cases.tc_act_001 import check_fuel_bounds
from simulation.test_cases.tc_sens_001 import check_no_truth_fallback
from simulation.validation.sensor_validation import ChannelHealth
from simulation.verification.evaluators import (
    ActuatorInvariant,
    ActuatorInvariantRequirementEvaluator,
    EventObservedRequirementEvaluator,
    FaultResponseTimeRequirementEvaluator,
    FuelCutoffResponseRequirementEvaluator,
    SensorHealthReachedRequirementEvaluator,
)
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def dropout_checks(channel: SensorChannel) -> tuple[Requirement, ...]:
    channel_name = channel.value
    return (
        check(
            f"REQ-{channel_name.upper()}-FAULT-INJECTION",
            "The sensor fault-injection event shall be recorded.",
            RequirementCategory.SENSOR_FAULT_RESPONSE,
            EventObservedRequirementEvaluator(EventType.SENSOR_FAULT_INJECTED),
        ),
        check(
            f"REQ-{channel_name.upper()}-HEALTH",
            "The faulted sensor channel shall become INVALID.",
            RequirementCategory.SENSOR_FAULT_RESPONSE,
            SensorHealthReachedRequirementEvaluator(
                channel,
                ChannelHealth.INVALID,
                reference_action_id="inject_dropout",
            ),
            RequirementCriticality.CRITICAL,
        ),
        check(
            f"REQ-{channel_name.upper()}-FAULT-RESPONSE",
            "Sensor dropout shall produce FAULT within 0.5 seconds.",
            RequirementCategory.SENSOR_FAULT_RESPONSE,
            FaultResponseTimeRequirementEvaluator(
                "inject_dropout",
                maximum_response_time_s=0.5,
                required_health=ChannelHealth.INVALID,
                health_signal=(
                    "rotor_speed" if channel is SensorChannel.ROTOR_SPEED else "egt"
                ),
            ),
            RequirementCriticality.CRITICAL,
        ),
        check(
            f"REQ-{channel_name.upper()}-FUEL-CUTOFF",
            "Sensor dropout shall produce zero fuel within one simulation step.",
            RequirementCategory.ACTUATOR_SAFETY,
            FuelCutoffResponseRequirementEvaluator(
                reference_action_id="inject_dropout",
                maximum_response_time_s=0.01,
            ),
            RequirementCriticality.CRITICAL,
        ),
        check_no_truth_fallback(channel),
        check(
            f"REQ-{channel_name.upper()}-CRITICAL-EVENT",
            "The automatic critical response event shall be recorded.",
            RequirementCategory.SENSOR_FAULT_RESPONSE,
            EventObservedRequirementEvaluator(EventType.AUTOMATIC_FAULT_REQUESTED),
            RequirementCriticality.CRITICAL,
        ),
        check(
            f"REQ-{channel_name.upper()}-FAULT-FUEL",
            "Fuel shall remain zero in FAULT.",
            RequirementCategory.ACTUATOR_SAFETY,
            ActuatorInvariantRequirementEvaluator(ActuatorInvariant.FUEL_ZERO_IN_FAULT),
            RequirementCriticality.CRITICAL,
        ),
        check_fuel_bounds(f"REQ-{channel_name.upper()}"),
    )
