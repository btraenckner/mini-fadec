"""Integration tests for closed-loop engine-speed control."""

import pytest

from simulation.configuration import jetcat_p1000_pro_profile
from simulation.controllers.speed_controller import (
    PIEngineSpeedController,
)
from simulation.core.types import AmbientConditions, ControlRequest, SensorData
from simulation.operation.engine_state import EngineOperatingState
from simulation.plants.pathsim_greybox.model import PathSimGreyBoxEngineModel
from simulation.sensors.fault_injection import SensorFaultInjector
from simulation.sensors.sensor_model import ConfigurableSensorModel
from simulation.validation.sensor_validation import (
    SensorSignalValidator,
    SensorValidationContext,
)


def test_controller_tracks_scheduled_rotor_speed() -> None:
    engine_model = PathSimGreyBoxEngineModel.running_at_idle()
    calibration = jetcat_p1000_pro_profile().fadec_calibration
    scheduler = calibration.speed_schedule
    controller = PIEngineSpeedController(scheduler, calibration.speed_controller)
    sensor_model = ConfigurableSensorModel()
    fault_injector = SensorFaultInjector()
    sensor_validator = SensorSignalValidator()
    ambient_conditions = AmbientConditions()
    control_request = ControlRequest(throttle_command=0.7)

    initial_speed_rpm = engine_model.state.rotor_speed_rpm
    assert initial_speed_rpm == pytest.approx(19_000.0)

    time_step_s = 0.01
    number_of_steps = int(10.0 / time_step_s)
    previous_fuel_command = 0.0

    for _ in range(number_of_steps):
        nominal_sensor_data = sensor_model.measure(
            engine_state=engine_model.state,
            time_step_s=time_step_s,
        )
        raw_sensor_data = fault_injector.apply(
            nominal_sensor_data,
            time_step_s=time_step_s,
        )
        validated_data = sensor_validator.update(
            raw_sensor_data,
            context=SensorValidationContext(
                operating_state=EngineOperatingState.RUNNING,
                fuel_enabled=True,
                fuel_command=previous_fuel_command,
                throttle_command=control_request.throttle_command,
            ),
            time_step_s=time_step_s,
        ).sensor_data
        assert validated_data.rotor_speed_rpm is not None
        assert validated_data.exhaust_temperature_c is not None
        sensor_data = SensorData(
            rotor_speed_rpm=validated_data.rotor_speed_rpm,
            exhaust_temperature_c=validated_data.exhaust_temperature_c,
        )
        actuator_command = controller.update(
            control_request=control_request,
            sensor_data=sensor_data,
            time_step_s=time_step_s,
        )

        assert 0.0 <= actuator_command.fuel_command <= 1.0

        engine_model.step(
            actuator_command=actuator_command,
            ambient_conditions=ambient_conditions,
            time_step_s=time_step_s,
        )
        previous_fuel_command = actuator_command.fuel_command

    speed_setpoint_rpm = scheduler.get_speed_setpoint_rpm(
        control_request.throttle_command
    )

    assert engine_model.state.rotor_speed_rpm > initial_speed_rpm
    assert engine_model.state.rotor_speed_rpm == pytest.approx(
        speed_setpoint_rpm,
        rel=0.02,
    )
