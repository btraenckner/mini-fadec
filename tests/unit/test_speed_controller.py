"""Unit tests for rotor-speed scheduling and control."""

import pytest

from simulation.controllers.speed_controller import (
    LinearThrottleToSpeedScheduler,
    PIEngineSpeedController,
    SpeedControllerParameters,
)
from simulation.core.types import ControlRequest, SensorData


@pytest.mark.parametrize(
    ("throttle_command", "expected_speed_setpoint_rpm"),
    [
        (0.0, 19_000.0),
        (1.0, 61_500.0),
        (-0.5, 19_000.0),
        (1.5, 61_500.0),
    ],
)
def test_scheduler_maps_clamped_throttle_to_speed(
    throttle_command: float,
    expected_speed_setpoint_rpm: float,
) -> None:
    scheduler = LinearThrottleToSpeedScheduler()

    speed_setpoint_rpm = scheduler.get_speed_setpoint_rpm(throttle_command)

    assert speed_setpoint_rpm == pytest.approx(expected_speed_setpoint_rpm)


@pytest.mark.parametrize("rotor_speed_rpm", [0.0, 19_000.0, 61_500.0, 200_000.0])
def test_controller_output_remains_normalized(rotor_speed_rpm: float) -> None:
    controller = PIEngineSpeedController()

    actuator_command = controller.update(
        control_request=ControlRequest(throttle_command=0.7),
        sensor_data=SensorData(
            rotor_speed_rpm=rotor_speed_rpm,
            exhaust_temperature_c=450.0,
        ),
        time_step_s=0.01,
    )

    assert 0.0 <= actuator_command.fuel_command <= 1.0


def test_controller_rejects_invalid_time_step() -> None:
    controller = PIEngineSpeedController()

    with pytest.raises(
        ValueError,
        match="time_step_s must be greater than zero",
    ):
        controller.update(
            control_request=ControlRequest(throttle_command=0.7),
            sensor_data=SensorData(
                rotor_speed_rpm=19_000.0,
                exhaust_temperature_c=450.0,
            ),
            time_step_s=0.0,
        )


def test_controller_reset_clears_accumulated_integral_state() -> None:
    controller = PIEngineSpeedController()
    control_request = ControlRequest(throttle_command=0.5)
    sensor_data = SensorData(
        rotor_speed_rpm=39_750.0,
        exhaust_temperature_c=550.0,
    )

    controller.update(
        control_request=control_request,
        sensor_data=sensor_data,
        time_step_s=1.0,
    )
    controller.reset()
    command_after_reset = controller.update(
        control_request=control_request,
        sensor_data=sensor_data,
        time_step_s=0.01,
    )

    fresh_controller = PIEngineSpeedController()
    fresh_command = fresh_controller.update(
        control_request=control_request,
        sensor_data=sensor_data,
        time_step_s=0.01,
    )

    assert command_after_reset.fuel_command == pytest.approx(
        fresh_command.fuel_command
    )


def test_large_step_does_not_accumulate_but_persistent_small_errors_do():
    controller = PIEngineSpeedController()
    request = ControlRequest(throttle_command=0.5)

    def command(rpm):
        return controller.update(request, SensorData(rpm, 500.0), 0.1).fuel_command

    expected = 550 / 3200 + (1 - 550 / 3200) * 0.5 - 0.43143 * 0.25
    assert command(40_250) == pytest.approx(expected)
    # Large but unsaturated error outside the integral band.
    assert expected < command(31_250) < 1
    assert command(40_250) == pytest.approx(expected)
    command(39_250)
    assert command(40_250) > expected


@pytest.mark.parametrize(
    "changes",
    [
        {"integration_band_rpm": 0.0},
        {"integration_band_rpm": float("nan")},
        {"idle_feedforward": -0.01},
        {"feedforward_curvature": 1.0},
    ],
)
def test_invalid_controller_schedule_is_rejected(changes):
    with pytest.raises(ValueError):
        SpeedControllerParameters(**changes)
