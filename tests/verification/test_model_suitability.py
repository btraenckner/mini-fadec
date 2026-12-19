"""Independent synthetic plant checks. No physical measurement data are used."""

import math

import pytest

from simulation.core.types import ActuatorCommand, AmbientConditions
from simulation.models.engine_model import FirstOrderEngineModel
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
                    - (15 + 100 * math.exp(-0.3 / 0.35))
                ),
            )
        )
    for coarse, medium, fine in zip(*errors):
        assert fine < medium / 12 < coarse / 144
    assert errors[-1][0] < 1e-8
    assert errors[-1][1] < 1e-7


def test_euler_starter_step_refinement_and_closed_form():
    errors = []
    for n in (40, 80, 160):
        plant = FirstOrderEngineModel()
        for _ in range(n):
            plant.step(ActuatorCommand(0, starter_commanded=True), AMBIENT, 0.8 / n)
        rpm = plant.state.rotor_speed_rpm
        assert rpm == pytest.approx(35000 * (1 - (1 - 1 / n) ** n))
        errors.append(abs(rpm - 35000 * (1 - math.exp(-1))))
    assert errors[2] < 0.51 * errors[1] < 0.51**2 * errors[0]


def test_guard_latches_across_releases_and_reset_clears():
    plant = PathSimGreyBoxEngineModel(
        PathSimGreyBoxConfig(
            initial_conditions=PathSimInitialConditions(
                normalized_speed=1.15, effective_fuel=1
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


def test_first_order_numerical_overshoot_is_separate_from_input_saturation():
    plant = FirstOrderEngineModel.running_at_idle()
    plant.step(ActuatorCommand(1.2, fuel_enabled=False), AMBIENT, 2.0)
    assert "command_clamp" in dict(plant.get_diagnostics().saturations)
    assert "speed_floor" in dict(plant.get_diagnostics().numerical_guards)
    plant.reset()
    assert not plant.get_diagnostics().numerical_guards


def test_cold_state_outside_model_domain_rejected():
    with pytest.raises(ValueError, match="below model domain"):
        PathSimGreyBoxEngineModel(initial_ambient=AmbientConditions(-90))


def test_unpowered_nonlinear_spool_decay_matches_separated_ode():
    # dn/dt = -a*n - b*n**2. The substitution u=1/n gives a linear equation.
    n0, a, b = 0.6, 0.04, 0.55
    model = PathSimGreyBoxEngineModel(
        PathSimGreyBoxConfig(
            initial_conditions=PathSimInitialConditions(normalized_speed=n0)
        )
    )
    for _ in range(100):
        model.step(ActuatorCommand(0, fuel_enabled=False), AMBIENT, 0.01)
    expected = a * n0 / ((a + b * n0) * math.exp(a) - b * n0)
    assert model.state.rotor_speed_rpm == pytest.approx(128000 * expected, rel=1e-10)
    assert not model.get_diagnostics().numerical_guards
