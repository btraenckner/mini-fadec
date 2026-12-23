"""Unit tests for the JetCat grey-box plant."""

import pytest

from simulation.core.types import ActuatorCommand, AmbientConditions
from simulation.plants.pathsim_greybox.model import PathSimGreyBoxEngineModel
from simulation.plants.pathsim_greybox.config import (
    PathSimGreyBoxConfig,
    PathSimInitialConditions,
)
from simulation.plants.pathsim_greybox.equations import (
    GreyBoxStateVector,
    GreyBoxInputs,
    calculate_algebraic_terms,
    calculate_state_derivative,
)


def test_engine_starts_stopped_by_default() -> None:
    engine_model = PathSimGreyBoxEngineModel()

    assert engine_model.state.rotor_speed_rpm == pytest.approx(0.0)
    assert engine_model.state.exhaust_temperature_c == pytest.approx(15.0)


def test_engine_starts_at_idle_speed() -> None:
    engine_model = PathSimGreyBoxEngineModel.running_at_idle()

    assert engine_model.state.rotor_speed_rpm == pytest.approx(19_000.0)


def test_engine_starts_at_idle_exhaust_temperature() -> None:
    engine_model = PathSimGreyBoxEngineModel.running_at_idle()

    assert engine_model.state.exhaust_temperature_c == pytest.approx(480.0)


def test_starter_command_accelerates_stopped_rotor() -> None:
    engine_model = PathSimGreyBoxEngineModel()

    engine_model.step(
        actuator_command=ActuatorCommand(
            fuel_command=0.0,
            starter_commanded=True,
            fuel_enabled=False,
        ),
        ambient_conditions=AmbientConditions(),
        time_step_s=0.1,
    )

    assert engine_model.state.rotor_speed_rpm > 0.0


def test_no_starter_and_no_fuel_keep_engine_stopped() -> None:
    engine_model = PathSimGreyBoxEngineModel()

    for _ in range(100):
        engine_model.step(
            actuator_command=ActuatorCommand(
                fuel_command=0.0,
                fuel_enabled=False,
            ),
            ambient_conditions=AmbientConditions(),
            time_step_s=0.01,
        )

    assert engine_model.state.rotor_speed_rpm == pytest.approx(0.0)
    assert engine_model.state.exhaust_temperature_c == pytest.approx(15.0)


def test_ignition_and_fuel_below_ignition_speed_do_not_light_engine() -> None:
    engine_model = PathSimGreyBoxEngineModel()

    for _ in range(100):
        engine_model.step(
            actuator_command=ActuatorCommand(
                fuel_command=0.25,
                ignition_commanded=True,
            ),
            ambient_conditions=AmbientConditions(),
            time_step_s=0.01,
        )

    assert engine_model.state.rotor_speed_rpm == pytest.approx(0.0)
    assert engine_model.state.exhaust_temperature_c == pytest.approx(15.0)


def test_ignition_and_start_fuel_at_cranking_speed_raise_temperature() -> None:
    engine_model = PathSimGreyBoxEngineModel()
    ambient_conditions = AmbientConditions()
    time_step_s = 0.01

    while engine_model.state.rotor_speed_rpm < 6_000.0:
        engine_model.step(
            actuator_command=ActuatorCommand(
                fuel_command=0.0,
                starter_commanded=True,
                fuel_enabled=False,
            ),
            ambient_conditions=ambient_conditions,
            time_step_s=time_step_s,
        )

    temperature_before_ignition_c = engine_model.state.exhaust_temperature_c

    for _ in range(100):
        engine_model.step(
            actuator_command=ActuatorCommand(
                fuel_command=0.25,
                starter_commanded=True,
                ignition_commanded=True,
            ),
            ambient_conditions=ambient_conditions,
            time_step_s=time_step_s,
        )

    assert (
        engine_model.state.exhaust_temperature_c
        > temperature_before_ignition_c
    )
    assert engine_model.state.rotor_speed_rpm > 6_000.0


def test_fuel_cutoff_causes_spool_down_and_temperature_decay() -> None:
    engine_model = PathSimGreyBoxEngineModel.running_at_idle()
    ambient_conditions = AmbientConditions()
    time_step_s = 0.01

    for _ in range(100):
        engine_model.step(
            actuator_command=ActuatorCommand(fuel_command=1.0),
            ambient_conditions=ambient_conditions,
            time_step_s=time_step_s,
        )

    speed_before_cutoff_rpm = engine_model.state.rotor_speed_rpm
    temperature_before_cutoff_c = engine_model.state.exhaust_temperature_c

    for _ in range(100):
        engine_model.step(
            actuator_command=ActuatorCommand(
                fuel_command=0.0,
                fuel_enabled=False,
            ),
            ambient_conditions=ambient_conditions,
            time_step_s=time_step_s,
        )

    assert engine_model.state.rotor_speed_rpm < speed_before_cutoff_rpm
    assert engine_model.state.exhaust_temperature_c < temperature_before_cutoff_c


def test_full_fuel_command_accelerates_engine() -> None:
    engine_model = PathSimGreyBoxEngineModel.running_at_idle()
    ambient_conditions = AmbientConditions()

    time_step_s = 0.01
    number_of_steps = int(3.0 / time_step_s)

    for _ in range(number_of_steps):
        engine_model.step(
            actuator_command=ActuatorCommand(
                fuel_command=1.0,
            ),
            ambient_conditions=ambient_conditions,
            time_step_s=time_step_s,
        )

    assert engine_model.state.rotor_speed_rpm > 57_000.0
    assert engine_model.state.rotor_speed_rpm < 61_500.0


def test_higher_fuel_command_increases_exhaust_temperature() -> None:
    lower_fuel_engine_model = PathSimGreyBoxEngineModel.running_at_idle()
    higher_fuel_engine_model = PathSimGreyBoxEngineModel.running_at_idle()

    lower_fuel_engine_model.step(
        actuator_command=ActuatorCommand(
            fuel_command=0.4,
        ),
        ambient_conditions=AmbientConditions(),
        time_step_s=0.01,
    )
    higher_fuel_engine_model.step(
        actuator_command=ActuatorCommand(
            fuel_command=0.8,
        ),
        ambient_conditions=AmbientConditions(),
        time_step_s=0.01,
    )

    assert (
        higher_fuel_engine_model.state.exhaust_temperature_c
        > lower_fuel_engine_model.state.exhaust_temperature_c
    )


@pytest.mark.parametrize(
    "rpm,fuel,thrust,temperature",
    [
        (19_000.0, 550.0, 45.0, 480.0),
        (61_500.0, 3_200.0, 1_100.0, 670.0),
    ],
)
def test_isa_equilibria_match_jetcat_endpoints(rpm, fuel, thrust, temperature):
    # Independent manufacturer anchors. The temperature points are assumed.
    config = PathSimGreyBoxConfig(
        initial_conditions=PathSimInitialConditions(
            effective_fuel=fuel / 3200,
            normalized_speed=rpm / 61500,
            gas_temperature_c=temperature,
        )
    )
    engine = PathSimGreyBoxEngineModel(config)
    assert engine.get_diagnostics().latest_thrust_n == pytest.approx(thrust)
    inputs = GreyBoxInputs(fuel / 3200, False, False, True, 15, 101325)
    state = GreyBoxStateVector(fuel / 3200, rpm / 61500, temperature)
    derivative = calculate_state_derivative(state, inputs, config)
    assert derivative.normalized_speed == pytest.approx(0, abs=1e-12)
    assert derivative.effective_fuel == 0
    for _ in range(100):
        output = engine.step(ActuatorCommand(fuel / 3200), AmbientConditions(), 0.01)
    assert engine.state.rotor_speed_rpm == pytest.approx(rpm)
    assert output.estimated_thrust_n == pytest.approx(thrust)
    assert output.estimated_fuel_flow_ml_min == pytest.approx(fuel)
    assert engine.state.exhaust_temperature_c == pytest.approx(temperature, abs=1)
    assert not engine.get_diagnostics().saturations


@pytest.mark.parametrize(
    "percent,rpm",
    [
        (10, 30600),
        (20, 37000),
        (30, 41800),
        (40, 45600),
        (50, 48900),
        (60, 51800),
        (70, 54400),
        (80, 56800),
        (90, 59000),
    ],
)
def test_approximate_usable_thrust_fraction_from_published_rpm_curve(percent, rpm):
    state = GreyBoxStateVector(0.5, rpm / 61500, 550)
    inputs = GreyBoxInputs(0.5, False, False, True, 15, 101325)
    terms = calculate_algebraic_terms(state, inputs, PathSimGreyBoxConfig())
    assert terms.thrust_n == pytest.approx(45 + (1100 - 45) * percent / 100)


def test_full_fuel_temperature_responds_without_using_the_rise_cap():
    engine = PathSimGreyBoxEngineModel.running_at_idle()
    temperatures = []
    for _ in range(900):
        engine.step(ActuatorCommand(1), AmbientConditions(), 0.01)
        temperatures.append(engine.state.exhaust_temperature_c)
    assert max(temperatures) > temperatures[-1]
    assert temperatures[-1] == pytest.approx(670, abs=1)
    assert not engine.get_diagnostics().saturations


def test_increasing_rotor_speed_reduces_equilibrium_exhaust_temperature():
    inputs = GreyBoxInputs(0.8, False, False, True, 15, 101325)

    def equilibrium(n):
        state = GreyBoxStateVector(0.8, n, 600)
        return calculate_algebraic_terms(
            state, inputs, PathSimGreyBoxConfig()
        ).equilibrium_temperature_c

    assert equilibrium(0.4) > equilibrium(0.8)


def test_coast_down_does_not_cool_below_ambient():
    engine = PathSimGreyBoxEngineModel.running_at_idle()
    for _ in range(1000):
        engine.step(ActuatorCommand(0, fuel_enabled=False), AmbientConditions(), 0.01)
        assert engine.state.exhaust_temperature_c >= 15
    assert engine.state.rotor_speed_rpm < 500
    assert engine.state.exhaust_temperature_c == pytest.approx(15, abs=0.01)


def test_invalid_time_step_is_rejected() -> None:
    engine_model = PathSimGreyBoxEngineModel.running_at_idle()

    with pytest.raises(
        ValueError,
        match="time_step_s must be finite and greater than zero",
    ):
        engine_model.step(
            actuator_command=ActuatorCommand(
                fuel_command=0.5,
            ),
            ambient_conditions=AmbientConditions(),
            time_step_s=0.0,
        )
