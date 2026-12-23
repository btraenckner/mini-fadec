"""Application-level integration tests for selectable engine plants."""

import csv
from dataclasses import replace
import json
from pathlib import Path

import pytest

from simulation.application.dashboard_model import DashboardSimulation
from simulation.application.engine_simulation import EngineSimulationCoordinator
from simulation.application.factory import create_application
from simulation.operation.engine_state import EngineOperatingState
from simulation.operation.state_machine import EngineOperationRequest
from simulation.plants.config import PlantSelectionConfig
from simulation.plants.factory import plant_selection_for
from simulation.plants.types import PlantModelKind, PlantSimulationError
from simulation.telemetry.recorder import RunRecorder, RunRecorderParameters


def test_application_defaults_to_jetcat_pathsim() -> None:
    default = create_application()
    pathsim = create_application(
        plant_config=plant_selection_for(
            PlantModelKind.PATHSIM_GREYBOX_V1
        )
    )

    assert default.engine_profile_id == "jetcat-p1000-pro"
    assert default.get_latest_snapshot().plant_model_id == "pathsim_greybox_v1"
    assert pathsim.get_latest_snapshot().plant_model_id == (
        "pathsim_greybox_v1"
    )
    assert default.coordinator.scheduler_config == pathsim.coordinator.scheduler_config
    assert type(default.coordinator.sensor_model) is type(
        pathsim.coordinator.sensor_model
    )
    assert type(default.coordinator.speed_controller) is type(
        pathsim.coordinator.speed_controller
    )


def test_pathsim_truth_flows_through_sensors_and_fadec_chain() -> None:
    service = create_application(
        plant_config=plant_selection_for("pathsim_greybox_v1")
    )
    service.request_start()

    while (
        service.get_latest_snapshot().operating_state
        is not EngineOperatingState.IDLE
    ):
        snapshot = service.step()
        assert snapshot.simulation_time_s < 5.0

    assert snapshot.rotor_speed_rpm > 0.0
    assert snapshot.measured_rotor_speed_rpm is not None
    assert snapshot.validated_rotor_speed_rpm is not None
    assert snapshot.plant_time_s == pytest.approx(snapshot.simulation_time_s)
    assert snapshot.plant_diagnostics is not None


def test_pathsim_reaches_maximum_speed_without_sustained_egt_limiting() -> None:
    coordinator = EngineSimulationCoordinator(
        plant_config=PlantSelectionConfig(
            model=PlantModelKind.PATHSIM_GREYBOX_V1
        )
    )
    startup_requested = True
    throttle_command = 0.0
    idle_reached = False
    maximum_egt_c = coordinator.snapshot.exhaust_temperature_c

    for _ in range(int(15.0 / 0.01)):
        snapshot = coordinator.step(
            EngineOperationRequest(
                throttle_command=throttle_command,
                startup_requested=startup_requested,
            ),
            time_step_s=0.01,
        )
        startup_requested = False
        maximum_egt_c = max(
            maximum_egt_c,
            snapshot.exhaust_temperature_c,
        )
        if snapshot.operating_state is EngineOperatingState.IDLE:
            idle_reached = True
            throttle_command = 1.0

    assert idle_reached
    assert snapshot.operating_state is EngineOperatingState.RUNNING
    assert snapshot.rotor_speed_rpm == pytest.approx(61_500.0, rel=0.02)
    assert maximum_egt_c <= (
        coordinator.egt_limiter.parameters.maximum_exhaust_temperature_c
    )
    assert snapshot.exhaust_temperature_c < (
        coordinator.egt_limiter.parameters.intervention_exhaust_temperature_c
    )
    assert not snapshot.egt_limiter_active


def test_plant_switching_is_off_only_and_creates_clean_state() -> None:
    service = create_application()
    service.set_throttle(0.9)

    config = service.coordinator.plant_config
    modified = replace(
        config, pathsim=replace(config.pathsim, fuel_time_constant_s=0.16)
    )
    service.select_plant_model(modified)
    selected = service.get_latest_snapshot()

    assert selected.plant_model_id == "pathsim_greybox_v1"
    assert selected.simulation_time_s == 0.0
    assert selected.allowed_fuel_command == 0.0
    assert selected.rotor_speed_rpm == 0.0
    assert service.get_plant_diagnostics().pathsim is not None
    assert service.get_plant_diagnostics().pathsim.effective_fuel == 0.0

    service.request_start()
    service.step()
    with pytest.raises(RuntimeError, match="only while the engine is OFF"):
        service.select_plant_model(config)


def test_retired_plant_rejected_without_fallback() -> None:
    service = create_application()
    before = service.get_latest_snapshot()
    with pytest.raises(ValueError, match="unknown plant model"):
        service.select_plant_model("first_order")
    assert service.get_latest_snapshot() == before


def test_dashboard_refresh_does_not_step_pathsim() -> None:
    service = create_application(
        plant_config=plant_selection_for("pathsim_greybox_v1")
    )
    dashboard = DashboardSimulation(service=service)
    before = service.get_plant_diagnostics()

    dashboard.advance(0.0)

    assert service.get_plant_diagnostics() == before


def test_independent_scheduler_guard_rejects_one_tick_of_clock_skew():
    service = create_application()
    service.coordinator.engine_model._adapter._simulation.time += service.base_tick_s
    with pytest.raises(PlantSimulationError, match="scheduler and plant time diverged"):
        service.step_one_tick()
    assert service.restart_required


def test_live_fault_reset_and_restart_across_96_second_clock_boundary():
    """Replay the long-running manual demo with the real 1 ms PathSim plant."""
    demo = DashboardSimulation()
    try:
        demo.controls.request_startup()
        for i in range(10_000):
            if i == 500:
                demo.controls.set_throttle(0.7)
            if i == 8_500:
                assert (
                    demo.get_latest_snapshot().operating_state
                    is EngineOperatingState.RUNNING
                )
                demo.controls.request_fault()
            if i == 9_645:
                assert (
                    demo.get_latest_snapshot().operating_state
                    is EngineOperatingState.FAULT
                )
                demo.controls.request_reset()
            if i == 9_700:
                assert (
                    demo.get_latest_snapshot().operating_state
                    is EngineOperatingState.OFF
                )
                demo.controls.set_throttle(0.0)
                demo.controls.request_startup()
            demo.advance(0.01)

        assert demo.get_latest_snapshot().operating_state is EngineOperatingState.IDLE
        timing = demo.get_scheduler_diagnostics()
        assert timing.current_tick == 100_000
        assert timing.total_missed_release_count == 0
        assert demo.service.get_plant_diagnostics().model_time_s == 100.0
    finally:
        demo.close()


def test_recording_contains_plant_snapshot_telemetry_and_metadata(tmp_path: Path):
    model_id = "pathsim_greybox_v1"
    recorder = RunRecorder(
        RunRecorderParameters(base_directory=tmp_path)
    )
    service = create_application(
        plant_config=plant_selection_for(model_id),
        recorder=recorder,
    )
    run_directory = service.start_recording(f"record-{model_id}")
    service.step(0.051)
    service.stop_recording()

    metadata = json.loads(
        (run_directory / "metadata.json").read_text(encoding="utf-8")
    )
    with (run_directory / "telemetry.csv").open(
        newline="",
        encoding="utf-8",
    ) as telemetry_file:
        rows = list(csv.DictReader(telemetry_file))

    assert metadata["plant_model_id"] == model_id
    assert metadata["plant_configuration"]
    assert metadata["configuration_summary"]["engine_definition_id"] == (
        "jetcat-p1000-pro-public-greybox"
    )
    assert metadata["configuration_summary"]["fadec_calibration_id"] == (
        "jetcat-p1000-pro-sil"
    )
    assert metadata["engine_definition"]["plant"]["model"] == model_id
    assert metadata["fadec_calibration"]["target_engine_id"] == (
        "jetcat-p1000-pro-public-greybox"
    )
    assert rows[-1]["plant_model_id"] == model_id
    assert float(rows[-1]["plant_time_s"]) == pytest.approx(0.051)
    assert metadata["pathsim_package_version"] == "0.24.0"
    assert rows[-1]["plant_effective_fuel"] != ""


def test_pathsim_failure_finalizes_active_recording(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorder = RunRecorder(
        RunRecorderParameters(base_directory=tmp_path)
    )
    service = create_application(
        plant_config=plant_selection_for("pathsim_greybox_v1"),
        recorder=recorder,
    )
    service.start_recording("pathsim-failure")
    plant = service.coordinator.engine_model
    monkeypatch.setattr(
        plant._adapter._simulation,  # type: ignore[attr-defined]  # noqa: SLF001
        "timestep",
        lambda *_args, **_kwargs: (False, 1.0, 1.0, 1, 0),
    )

    with pytest.raises(PlantSimulationError):
        service.step_one_tick()

    assert not recorder.is_recording
    assert recorder.status is not None
    assert recorder.status.completion_status == "incomplete"
    assert service.restart_required
    with pytest.raises(PlantSimulationError, match="Restart"):
        service.step()
    service.start_new_session()
    assert not service.restart_required
    assert service.get_latest_snapshot().operating_state is EngineOperatingState.OFF
    assert service.coordinator.engine_model is not plant
    assert service.step().simulation_time_s > 0
    service.start_recording("next-session")
    try:
        with pytest.raises(RuntimeError, match="Stop recording"):
            service.start_new_session()
        assert recorder.is_recording
    finally:
        service.close()
