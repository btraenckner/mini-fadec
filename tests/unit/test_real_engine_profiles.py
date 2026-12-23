"""Tests for selectable public-data engine configuration profiles."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from simulation.application.factory import create_application
from simulation.configuration import (
    JETCAT_P1000_PRO_PROFILE_ID,
    JETCAT_P550_PRO_PROFILE_ID,
    ConfigurationCompatibilityError,
    EngineProfileFidelity,
    get_engine_profile,
    list_engine_profiles,
    validate_engine_fadec_compatibility,
)
from simulation.operation.engine_state import EngineOperatingState
from simulation.core.types import ActuatorCommand, AmbientConditions
from simulation.plants.factory import create_engine_plant
from simulation.plants.interfaces import EnginePlant
from simulation.plants.pathsim_greybox.config import PathSimInitialConditions
from simulation.plants.types import PlantModelKind
from simulation.telemetry.recorder import RunRecorder, RunRecorderParameters


def test_profile_registry_has_one_fixed_controller_and_two_serializable_plants() -> (
    None
):
    profiles = list_engine_profiles()

    assert tuple(profile.profile_id for profile in profiles) == (
        JETCAT_P1000_PRO_PROFILE_ID,
        JETCAT_P550_PRO_PROFILE_ID,
    )
    large, small = profiles
    assert large.fadec_calibration.to_dict() == small.fadec_calibration.to_dict()
    assert large.engine_definition.actuators == small.engine_definition.actuators
    assert large.engine_definition.sensors == small.engine_definition.sensors
    assert not large.compatibility_issues
    validate_engine_fadec_compatibility(
        large.engine_definition, large.fadec_calibration
    )
    for profile in profiles:
        json.dumps(profile.engine_definition.to_dict())
        json.dumps(profile.fadec_calibration.to_dict())
        assert profile.engine_definition.provenance.data_quality


def test_comparison_does_not_allow_arbitrary_incompatible_pairs():
    small = get_engine_profile(JETCAT_P550_PRO_PROFILE_ID)
    engine, cal = small.engine_definition, small.fadec_calibration
    assert {issue.code for issue in small.compatibility_issues} == {
        "target_engine",
        "idle_speed",
        "plant_ignition_speed",
    }
    with pytest.raises(ConfigurationCompatibilityError, match="target_engine"):
        validate_engine_fadec_compatibility(engine, cal)
    with pytest.raises(ConfigurationCompatibilityError, match="target_engine"):
        create_application(engine_definition=engine, fadec_calibration=cal)
    with pytest.raises(ConfigurationCompatibilityError, match="comparison_pair"):
        replace(small, fadec_calibration=replace(cal, calibration_version="other"))
    with pytest.raises(ConfigurationCompatibilityError, match="comparison_pair"):
        create_application(
            engine_profile=small,
            plant_config=replace(
                engine.plant,
                pathsim=replace(engine.plant.pathsim, normalized_inertia=2.0),
            ),
        )


@pytest.mark.parametrize(
    "profile_id, idle, maximum",
    [
        (JETCAT_P1000_PRO_PROFILE_ID, (19_000, 45, 550), (61_500, 1100, 3200)),
        (JETCAT_P550_PRO_PROFILE_ID, (26_000, 28, 300), (83_000, 550, 1650)),
    ],
)
def test_common_plant_interface_reproduces_both_isa_endpoints(
    profile_id, idle, maximum
):
    profile = get_engine_profile(profile_id)
    plant_config = profile.engine_definition.plant
    for speed, thrust, flow in (idle, maximum):
        fuel = flow / maximum[2]
        initial = PathSimInitialConditions(
            effective_fuel=fuel, normalized_speed=speed / maximum[0]
        )
        plant = create_engine_plant(
            replace(
                plant_config,
                pathsim=replace(plant_config.pathsim, initial_conditions=initial),
            )
        )
        assert isinstance(plant, EnginePlant)
        outputs = plant.step(ActuatorCommand(fuel), AmbientConditions(), 0.01)
        assert plant.state.rotor_speed_rpm == pytest.approx(speed, abs=1e-6)
        assert outputs.estimated_thrust_n == pytest.approx(thrust)
        assert outputs.estimated_fuel_flow_ml_min == pytest.approx(flow)
        plant.reset()
        assert plant.get_diagnostics().step_count == 0


def test_jetcat_profile_contains_published_hardware_data() -> None:
    profile = get_engine_profile(JETCAT_P1000_PRO_PROFILE_ID)
    hardware = profile.engine_definition.hardware

    assert profile.fidelity is EngineProfileFidelity.PUBLIC_DATA_GREY_BOX
    assert hardware.part_number == "71157-0000"
    assert hardware.idle_speed_rpm == pytest.approx(19_000.0)
    assert hardware.maximum_speed_rpm == pytest.approx(61_500.0)
    assert hardware.idle_thrust_n == pytest.approx(45.0)
    assert hardware.maximum_thrust_n == pytest.approx(1_100.0)
    assert hardware.maximum_fuel_flow_ml_min == pytest.approx(3_200.0)
    assert hardware.maximum_exhaust_temperature_c == pytest.approx(750.0)
    assert hardware.mass_kg == pytest.approx(11.0)
    assert hardware.generator_output_w == pytest.approx(500.0)
    assert hardware.dc_dc_converter_output_w == pytest.approx(180.0)
    assert "CAN bus" in hardware.communication_interfaces
    assert len(profile.engine_definition.provenance.sources) == 3


@pytest.mark.parametrize(
    "retired", ["aerodesignworks-b350-stg", "mini-fadec-reference"]
)
def test_removed_profiles_fail_explicitly(retired):
    with pytest.raises(KeyError, match="unknown engine profile"):
        create_application(engine_profile=retired)


def test_application_selects_profile_and_preserves_requested_backend() -> None:
    service = create_application()
    service.select_plant_model(PlantModelKind.PATHSIM_GREYBOX_V1)

    selected = service.select_engine_profile(JETCAT_P1000_PRO_PROFILE_ID)

    assert selected.profile_id == JETCAT_P1000_PRO_PROFILE_ID
    assert service.engine_definition is not None
    assert service.engine_definition.engine_id == (
        "jetcat-p1000-pro-public-greybox"
    )
    assert service.fadec_calibration is not None
    assert service.fadec_calibration.target_engine_id == (
        service.engine_definition.engine_id
    )
    assert service.coordinator.plant_config.model is (
        PlantModelKind.PATHSIM_GREYBOX_V1
    )
    assert service.get_latest_snapshot().simulation_time_s == 0.0
    assert service.engine_profile_id == JETCAT_P1000_PRO_PROFILE_ID


def test_reselecting_current_profile_preserves_state():
    service = create_application()
    service.request_start()
    before = service.step()
    service.select_engine_profile(JETCAT_P1000_PRO_PROFILE_ID)
    assert service.get_latest_snapshot() == before


def test_recording_captures_profile_identity_sources_and_assumptions(
    tmp_path: Path,
) -> None:
    recorder = RunRecorder(RunRecorderParameters(base_directory=tmp_path))
    service = create_application(
        engine_profile=JETCAT_P1000_PRO_PROFILE_ID,
        recorder=recorder,
    )

    run_directory = service.start_recording("jetcat-profile")
    service.step_one_tick()
    service.stop_recording()
    metadata = json.loads(
        (run_directory / "metadata.json").read_text(encoding="utf-8")
    )

    assert metadata["configuration_summary"]["engine_profile_id"] == (
        JETCAT_P1000_PRO_PROFILE_ID
    )
    assert metadata["engine_definition"]["hardware"]["maximum_thrust_n"] == (
        1_100.0
    )
    assert metadata["engine_definition"]["provenance"]["sources"]
    assert metadata["engine_definition"]["provenance"][
        "modelling_assumptions"
    ]


def test_jetcat_profile_reaches_published_full_power_without_exceeding_limits():
    profile = get_engine_profile(JETCAT_P1000_PRO_PROFILE_ID)
    service = create_application(sensor_random_seed=0)
    idle_duration_s = 8.0
    run_duration_s = 12.0
    service.set_throttle(0.0)
    service.request_start()

    maximum_egt_c = service.get_latest_snapshot().exhaust_temperature_c
    maximum_speed_rpm = service.get_latest_snapshot().rotor_speed_rpm
    for _ in range(round(idle_duration_s / service.base_tick_s)):
        snapshot = service.step_one_tick()
        maximum_egt_c = max(maximum_egt_c, snapshot.exhaust_temperature_c)
        maximum_speed_rpm = max(maximum_speed_rpm, snapshot.rotor_speed_rpm)
    service.set_throttle(1.0)
    for _ in range(round(run_duration_s / service.base_tick_s)):
        snapshot = service.step_one_tick()
        maximum_egt_c = max(maximum_egt_c, snapshot.exhaust_temperature_c)
        maximum_speed_rpm = max(maximum_speed_rpm, snapshot.rotor_speed_rpm)
        assert 0.0 <= snapshot.allowed_fuel_command <= 1.0

    envelope = profile.engine_definition.operating_envelope
    assert snapshot.operating_state is EngineOperatingState.RUNNING
    assert snapshot.rotor_speed_rpm == pytest.approx(
        envelope.maximum_continuous_speed_rpm,
        rel=0.02,
    )
    assert snapshot.estimated_thrust_n == pytest.approx(
        profile.engine_definition.hardware.maximum_thrust_n,
        rel=0.03,
    )
    assert maximum_egt_c <= (
        envelope.maximum_transient_exhaust_temperature_c + 1.0
    )
    assert maximum_speed_rpm <= envelope.maximum_transient_speed_rpm
