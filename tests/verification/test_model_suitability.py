"""Independent synthetic plant checks. No physical measurement data are used."""

import math

import pytest

from simulation.core.types import ActuatorCommand, AmbientConditions
from simulation.plants.factory import create_engine_plant
from simulation.plants.interfaces import EnginePlant
from simulation.plants.pathsim_greybox.config import (
    PathSimGreyBoxConfig,
    PathSimInitialConditions,
    PathSimSolverConfig,
)
from simulation.plants.pathsim_greybox.model import PathSimGreyBoxEngineModel
from simulation.plants.types import PlantModelKind

AMBIENT = AmbientConditions()


@pytest.mark.parametrize("kind", list(PlantModelKind))
def test_public_interface_reset_replays_truth_outputs_and_diagnostics(kind):
    plant = create_engine_plant(kind)
    assert isinstance(plant, EnginePlant)

    def replay():
        history = []
        for i in range(120):
            outputs = plant.step(
                ActuatorCommand(
                    0.2, starter_commanded=True, ignition_commanded=i >= 40
                ),
                AMBIENT,
                0.005,
            )
            diag = plant.get_diagnostics()
            assert diag.model_time_s == pytest.approx((i + 1) * 0.005)
            assert diag.latest_rotor_speed_rpm == plant.state.rotor_speed_rpm
            assert (
                diag.latest_exhaust_temperature_c == plant.state.exhaust_temperature_c
            )
            assert not diag.numerical_guards
            assert all(
                math.isfinite(x) and x >= 0
                for x in (
                    diag.latest_rotor_speed_rpm,
                    outputs.estimated_thrust_n,
                    outputs.estimated_fuel_flow_ml_min,
                )
            )
            history.append((outputs, diag))
        return history

    first = replay()
    plant.reset()
    assert plant.get_diagnostics().step_count == 0
    assert replay() == first


def test_decoupled_rk4_lags_converge_to_analytical_solutions():
    # At zero speed without ignition there is no turbine torque or heating.
    errors = []
    for count in (1, 2, 4):
        plant = PathSimGreyBoxEngineModel(
            PathSimGreyBoxConfig(
                initial_conditions=PathSimInitialConditions(gas_temperature_c=115),
                solver=PathSimSolverConfig(internal_substep_count=count),
            )
        )
        for _ in range(10):
            plant.step(ActuatorCommand(0.6), AMBIENT, 0.03)
        diag = plant.get_diagnostics()
        assert diag.latest_rotor_speed_rpm == 0
        assert not diag.numerical_guards
        errors.append(
            (
                abs(diag.pathsim.effective_fuel - 0.6 * (1 - math.exp(-0.3 / 0.15))),
                abs(
                    diag.latest_exhaust_temperature_c
                    - (15 + 100 * math.exp(-0.3 / 0.7))
                ),
            )
        )
    for coarse, medium, fine in zip(*errors):
        assert fine < medium / 12 < coarse / 144
    assert errors[-1][0] < 1e-8
    assert errors[-1][1] < 1e-7


def test_starter_with_zero_load_matches_constant_acceleration():
    config = PathSimGreyBoxConfig(
        compressor_load_gain_per_s=0, friction_load_gain_per_s=0
    )
    plant = PathSimGreyBoxEngineModel(config)
    for _ in range(80):
        plant.step(ActuatorCommand(0, starter_commanded=True), AMBIENT, 0.01)
    expected = 0.8 * config.starter_torque_gain_per_s / config.normalized_inertia
    assert plant.state.rotor_speed_rpm == pytest.approx(
        expected * config.maximum_speed_rpm
    )


def test_guard_latches_across_releases_and_reset_clears():
    plant = PathSimGreyBoxEngineModel(
        PathSimGreyBoxConfig(
            maximum_normalized_speed=0.9,
            maximum_combustion_temperature_rise_c=600,
            initial_conditions=PathSimInitialConditions(
                normalized_speed=0.9, effective_fuel=1
            ),
        )
    )
    plant.step(ActuatorCommand(1), AMBIENT, 0.001)
    first = plant.get_diagnostics()
    assert "speed_derivative" in dict(first.numerical_guards)
    assert "temperature_rise_cap" in dict(first.saturations)
    plant.step(ActuatorCommand(0), AMBIENT, 0.001)
    assert plant.get_diagnostics().numerical_guards == first.numerical_guards
    plant.reset()
    assert not plant.get_diagnostics().numerical_guards
    assert not plant.get_diagnostics().saturations


def test_input_saturation_does_not_count_as_integrator_clipping():
    plant = PathSimGreyBoxEngineModel.running_at_idle()
    plant.step(ActuatorCommand(1.2), AMBIENT, 0.01)
    assert "command_clamp" in dict(plant.get_diagnostics().saturations)
    assert not plant.get_diagnostics().numerical_guards
    plant.reset()
    assert not plant.get_diagnostics().saturations


def test_cold_state_outside_model_domain_rejected():
    with pytest.raises(ValueError, match="below model domain"):
        PathSimGreyBoxEngineModel(initial_ambient=AmbientConditions(-90))


def test_unpowered_nonlinear_spool_decay_matches_separated_ode():
    # Independent quadrature of dt/dn for the unpowered nonlinear spool.
    n0 = 0.6
    config = PathSimGreyBoxConfig(
        initial_conditions=PathSimInitialConditions(normalized_speed=n0)
    )
    model = PathSimGreyBoxEngineModel(config)
    for _ in range(100):
        model.step(ActuatorCommand(0, fuel_enabled=False), AMBIENT, 0.01)
    end = model.state.rotor_speed_rpm / config.maximum_speed_rpm
    width = (n0 - end) / 10000
    elapsed = 0.0
    for i in range(10000):
        n = end + (i + 0.5) * width
        load = (
            config.compressor_load_gain_per_s * n * n
            + config.friction_load_gain_per_s
            * n
            / (n + config.friction_knee_speed_ratio)
        )
        elapsed += width * config.normalized_inertia / load
    assert elapsed == pytest.approx(1.0, abs=1e-8)
    assert not model.get_diagnostics().numerical_guards
