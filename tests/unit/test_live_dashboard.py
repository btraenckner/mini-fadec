"""Exercise the native dashboard, its command queue and actual recorded output."""

import csv
import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from simulation.application.dashboard_model import DashboardSimulation
from simulation.application.live_dashboard import LiveEngineDashboard
from simulation.application.simulation_service import SimulationService
from simulation.scenarios.actions import AddMarkerAction
from simulation.scenarios.definitions import Scenario
from simulation.scenarios.library import list_all_scenarios
from simulation.scenarios.triggers import AtTimeTrigger
from simulation.telemetry.metadata import GitMetadata
from simulation.telemetry.recorder import RunRecorder, RunRecorderParameters
from simulation.ui.live import LivePage
from simulation.ui.theme import apply_theme
from simulation.validation.sensor_validation import ChannelHealth


@pytest.fixture
def create_dashboard(qtbot, qapp):
    apply_theme(qapp)
    pages = []

    def create(sim):
        p = LivePage(sim)
        pages.append(p)
        qtbot.addWidget(p)
        p.resize(1150, 660)
        p.show()
        qtbot.waitUntil(lambda: p.frame is not None, timeout=5000)
        return p

    yield create
    for p in pages:
        p.timer.stop()
        p.session.requestInterruption()
        assert p.session.wait(5000)


@pytest.fixture
def dashboard(create_dashboard):
    return create_dashboard(DashboardSimulation())


@pytest.fixture
def recording_dashboard(create_dashboard, tmp_path):
    recorder = RunRecorder(
        RunRecorderParameters(base_directory=tmp_path),
        wall_clock=lambda: datetime(2026, 7, 20, tzinfo=timezone.utc),
        git_metadata_provider=lambda _: GitMetadata(),
    )
    return create_dashboard(
        DashboardSimulation(service=SimulationService(recorder=recorder))
    )


def activate(field, index):
    assert field.isEnabled() and index >= 0
    field.setCurrentIndex(index)
    field.activated.emit(index)


def settle(qtbot, p):
    qtbot.waitUntil(lambda: not p.pending, timeout=5000)


def inject(qtbot, p, kind, value="", channel=1):
    p.tabs.setCurrentIndex(1)
    p.channel.setCurrentIndex(channel)
    p.fault_kind.setCurrentIndex(kind)
    p.value.setText(value)
    p.inject.click()
    settle(qtbot, p)
    assert p.tabs.currentIndex() == 1


def test_dashboard_advances_and_refreshes_live_signals(dashboard, qtbot):
    p = dashboard
    p.engine_buttons[0].click()
    qtbot.waitUntil(lambda: p.frame.snapshot.simulation_time_s >= 0.02)
    assert p.values[0].text() in ("CRANKING", "IGNITION", "IDLE")
    assert len(p.frame.history["times_s"]) >= 2
    for k, (line, _, _) in p.charts.lines.items():
        x, y = line.getData()
        np.testing.assert_equal(x, p.frame.history["times_s"])
        np.testing.assert_equal(y, p.frame.history[k])
    assert p.sensor_labels["Period", 1].text() == "5 ms"
    p.play.click()
    settle(qtbot, p)
    assert not p.frame.playing


def test_dashboard_uses_grouped_dark_theme_and_live_status_indicators(dashboard, qapp):
    p = dashboard
    assert qapp.palette().window().color().lightness() < 64
    assert p.status.text() == "PAUSED"
    assert p.values[0].text() == "OFF"
    assert p.values[1].text() == "INVALID"
    assert p.values[1].property("tone") == "bad"
    assert len(p.charts.plots) == 4


def test_scenario_dropdown_shows_every_full_label_with_readable_spacing(dashboard):
    box = dashboard.scenario
    scenarios = list_all_scenarios()
    assert box.count() == len(scenarios)
    for i, scenario in enumerate(scenarios):
        assert scenario.scenario_id in box.itemText(i)
        assert (
            box.fontMetrics().horizontalAdvance(box.itemText(i))
            < box.view().minimumWidth()
        )


def test_dashboard_plant_panel_selects_pathsim_and_shows_diagnostics(dashboard, qtbot):
    p = dashboard
    p.tabs.setCurrentIndex(2)
    assert p.plant.count() == 1 and not p.plant.isEnabled()
    settle(qtbot, p)
    assert "PathSim" in p.info.text()
    assert "fuel_time_constant_s" in p.metadata.toPlainText()
    p.tabs.setCurrentIndex(4)
    p.play.click()
    qtbot.waitUntil(lambda: p.frame.snapshot.simulation_time_s > 0)
    assert any("effective_fuel" in row["field"] for row in p.details.model.rows)
    assert "0.24.0" in p.metadata.toPlainText()


def test_dashboard_hides_plant_selector_with_plant_panel(dashboard):
    p = dashboard
    assert not p.plant.isVisible()
    p.tabs.setCurrentIndex(2)
    assert p.plant.isVisible()
    p.tabs.setCurrentIndex(0)
    assert not p.plant.isVisible()


def test_dashboard_selects_engine_profile_and_displays_evidence_level(dashboard, qtbot):
    p = dashboard
    assert p.profile.count() == 2 and p.profile.isEnabled()
    settle(qtbot, p)
    assert p.frame.profile == "jetcat-p1000-pro"
    assert "public-data grey-box" in p.info.text()
    assert "calibration_id" in p.metadata.toPlainText()


def test_swap_engine_preserves_controller_and_timing_and_resets_inputs(
    recording_dashboard, qtbot, monkeypatch
):
    p = recording_dashboard
    activate(p.scheduler, p.scheduler.findData("slow-controller"))
    settle(qtbot, p)
    p.throttle.setValue(60)
    inject(qtbot, p, 0, "25")
    p.setup_button.click()
    p.record.click()
    settle(qtbot, p)
    assert not p.profile.isEnabled()
    p.record.click()
    settle(qtbot, p)
    before = p.frame.profile_info
    activate(p.profile, p.profile.findData("jetcat-p550-pro"))
    settle(qtbot, p)
    assert not p.notice.isVisible()
    assert p.frame.model["configuration"]["maximum_thrust_n"] == 550
    assert p.frame.snapshot.scheduler_preset == "slow-controller"
    assert p.frame.profile_info["calibration_id"] == before["calibration_id"]
    assert "Comparison only" in p.info.text()
    assert p.frame.sensor_faults == ("none", "none") and p.throttle.value() == 0
    assert p.frame.timing.current_tick == 0 and not p.frame.playing
    p.engine_buttons[0].click()
    qtbot.waitUntil(
        lambda: not p.pending and p.frame.snapshot.operating_state.value != "OFF"
    )
    assert not p.profile.isEnabled()
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.Yes)
    p.restart.click()
    settle(qtbot, p)
    assert p.frame.profile == "jetcat-p550-pro"
    activate(p.profile, p.profile.findData("jetcat-p1000-pro"))
    settle(qtbot, p)
    assert p.frame.model["configuration"]["maximum_thrust_n"] == 1100
    assert not p.frame.profile_info["compatibility_issues"]
    assert "Comparison only" not in p.info.text()


def test_dashboard_axes_follow_selected_engine_profile_and_egt_limits(dashboard, qtbot):
    p = dashboard
    assert "JetCat" in p.profile.currentText()
    p.step.click()
    qtbot.waitUntil(lambda: p.frame.snapshot.simulation_time_s > 0)
    np.testing.assert_allclose(p.intervene.getData()[1], (700, 700))
    np.testing.assert_allclose(p.limit.getData()[1], (720, 720))
    qtbot.waitUntil(lambda: p.charts.plots[1].viewRange()[1][1] >= 720)


def test_dashboard_axes_expand_for_outliers_and_negative_fault_values(
    create_dashboard, qtbot
):
    sim = DashboardSimulation()
    sim.history.append(
        replace(
            sim.get_latest_snapshot(),
            simulation_time_s=1.0,
            speed_setpoint_rpm=220000.0,
            rotor_speed_rpm=225000.0,
            measured_rotor_speed_rpm=250000.0,
            validated_rotor_speed_rpm=None,
            exhaust_temperature_c=1200.0,
            measured_exhaust_temperature_c=-200.0,
            validated_exhaust_temperature_c=None,
            estimated_thrust_n=2000.0,
        )
    )
    p = create_dashboard(sim)
    speed, egt, _, thrust = p.charts.plots
    qtbot.waitUntil(lambda: speed.viewRange()[1][1] > 250000)
    assert egt.viewRange()[1][0] < -200 and egt.viewRange()[1][1] > 1200
    assert thrust.viewRange()[1][1] > 2000


def test_dashboard_plant_selection_rejection_is_visible_while_running(dashboard, qtbot):
    p = dashboard
    p.engine_buttons[0].click()
    qtbot.waitUntil(lambda: p.values[0].text() != "OFF")
    assert not p.plant.isEnabled()
    p.send("plant", "first_order")
    settle(qtbot, p)
    assert p.notice.isVisible()
    assert p.frame.snapshot.plant_model_id == "pathsim_greybox_v1"


def test_dashboard_timing_panel_displays_read_only_diagnostics(dashboard, qtbot):
    p = dashboard
    p.tabs.setCurrentIndex(3)
    assert "nominal-multirate" in p.timing_info.text()
    assert {"plant", "controller"}.issubset(
        {r["task_name"] for r in p.tasks.model.rows}
    )
    assert not p.tasks.model.flags(p.tasks.model.index(0, 0)) & Qt.ItemIsEditable
    p.tasks.query.setText("plant")
    assert p.tasks.proxy.rowCount() == 1
    activate(p.scheduler, (p.scheduler.currentIndex() + 1) % p.scheduler.count())
    settle(qtbot, p)
    assert p.scheduler.currentText() == p.frame.timing.preset_name


def test_dashboard_spacing_separates_labels_events_and_left_panels(dashboard):
    a, b = dashboard.panes.widget(0), dashboard.panes.widget(1)
    assert a.geometry().right() < b.geometry().left()
    assert dashboard.tabs.geometry().bottom() < dashboard.record_panel.geometry().top()


def test_dashboard_saves_final_figure(tmp_path, qtbot, settings):
    path = tmp_path / "dashboard.png"
    view = LiveEngineDashboard(result_path=path, settings=settings)
    qtbot.addWidget(view)
    view.show()
    qtbot.waitUntil(lambda: view.live.frame is not None and view.live.frame.playing)
    assert view.stack.currentWidget() == view.live
    view.save_figure()
    assert path.read_bytes().startswith(b"\x89PNG")
    with pytest.raises(FileExistsError):
        view.save_figure()
    view.close(save_result=False)
    qtbot.waitUntil(lambda: view.closing)


def test_dashboard_displays_unavailable_faulted_measurement(dashboard, qtbot):
    p = dashboard
    inject(qtbot, p, 2)
    p.play.click()
    qtbot.waitUntil(lambda: p.frame.snapshot.simulation_time_s > 0)
    assert p.frame.snapshot.measured_exhaust_temperature_c is None
    assert p.sensor_labels["Measured", 2].text() == "—"
    assert p.sensor_labels["Health", 2].text() == "INVALID"


def test_dashboard_compacts_extreme_fault_values_inside_status_card(dashboard, qtbot):
    p = dashboard
    inject(qtbot, p, 3, "1e300")
    p.tabs.setCurrentIndex(0)
    p.play.click()
    label = p.sensor_labels["Measured", 2]
    qtbot.waitUntil(lambda: label.text() == "1.00e+300")
    assert label.fontMetrics().horizontalAdvance(label.text()) <= label.width()


def test_dashboard_exposes_every_sensor_fault_type(dashboard):
    p = dashboard
    assert [p.channel.itemText(i) for i in range(p.channel.count())] == [
        "Rotor speed",
        "EGT",
    ]
    assert [p.fault_kind.itemText(i) for i in range(p.fault_kind.count())] == [
        "Bias",
        "Stuck",
        "Dropout",
        "Forced value",
        "Noise",
        "Drift",
    ]


def test_dashboard_widgets_inject_and_replace_a_selected_fault(dashboard, qtbot):
    p = dashboard
    messages = []
    p.logged.connect(lambda m, _: messages.append(m))
    inject(qtbot, p, 0, "25")
    p.play.click()
    qtbot.waitUntil(lambda: p.frame.snapshot.simulation_time_s > 0)
    assert p.frame.snapshot.exhaust_temperature_fault_parameters
    assert 25 in dict(p.frame.snapshot.exhaust_temperature_fault_parameters).values()
    inject(qtbot, p, 3, "1000")
    qtbot.waitUntil(lambda: p.frame.snapshot.measured_exhaust_temperature_c == 1000)
    assert "Injected EGT sensor" in messages[-1]


def test_dashboard_clear_channel_exposes_validation_recovery(dashboard, qtbot):
    p = dashboard
    messages = []
    p.logged.connect(lambda m, _: messages.append(m))
    inject(qtbot, p, 2)
    p.play.click()
    qtbot.waitUntil(lambda: p.frame.snapshot.simulation_time_s > 0)
    assert p.frame.snapshot.exhaust_temperature_health == ChannelHealth.INVALID
    p.clear.click()
    qtbot.waitUntil(
        lambda: p.frame.snapshot.exhaust_temperature_health == ChannelHealth.VALID
    )
    assert "recovery in progress" in messages[-1]
    assert any("SUSPECT" in str(e) for e in p.frame.events)


def test_dashboard_clear_all_removes_faults_from_both_channels(dashboard, qtbot):
    p = dashboard
    inject(qtbot, p, 0, "25")
    inject(qtbot, p, 0, "500", 0)
    p.play.click()
    qtbot.waitUntil(lambda: p.frame.snapshot.rotor_speed_fault != "none")
    assert p.frame.snapshot.exhaust_temperature_fault != "none"
    p.clear_all.click()
    qtbot.waitUntil(lambda: p.frame.snapshot.rotor_speed_fault == "none")
    assert p.frame.snapshot.exhaust_temperature_fault == "none"


@pytest.mark.parametrize("invalid", ["not-a-number", "nan"])
def test_dashboard_reports_invalid_fault_input_without_raising(
    dashboard, qtbot, invalid
):
    inject(qtbot, dashboard, 0, invalid)
    assert dashboard.value.property("invalid")
    assert dashboard.notice.text().startswith("Invalid fault input:")


def test_dashboard_starts_and_stops_named_recording(recording_dashboard, qtbot):
    p = recording_dashboard
    p.run_name.setText("dashboard test")
    p.record.click()
    settle(qtbot, p)
    assert "dashboard_test" in p.frame.recording_path
    assert p.frame.recording and p.record.text() == "Stop rec"
    p.play.click()
    qtbot.waitUntil(lambda: p.frame.snapshot.simulation_time_s >= 0.12)
    p.record.click()
    settle(qtbot, p)
    assert not p.frame.recording and p.inspect.isEnabled()
    directory = Path(p.frame.recording_path)
    with (directory / "events.csv").open() as f:
        health = [
            e for e in csv.DictReader(f) if e["event_type"] == "SENSOR_HEALTH_CHANGED"
        ]
    assert len(health) == 2
    assert all(
        json.loads(e["old_value"]) == "INVALID"
        and json.loads(e["new_value"]) == "VALID"
        for e in health
    )
    with (directory / "telemetry.csv").open() as f:
        assert len(list(csv.DictReader(f))) >= 3
    with qtbot.waitSignal(p.recordingReady) as observed:
        p.inspect.click()
    assert observed.args == [directory]


def test_dashboard_reports_duplicate_recording_start_without_crashing(
    recording_dashboard, qtbot
):
    p = recording_dashboard
    p.record.click()
    settle(qtbot, p)
    p.send("record", "duplicate")
    settle(qtbot, p)
    assert "already active" in p.notice.text()


@pytest.mark.parametrize("pause", [False, True])
def test_restart_is_available_during_manual_operation(
    dashboard, qtbot, monkeypatch, pause
):
    p = dashboard
    assert p.restart.isVisible() and p.restart.isEnabled()
    assert p.engine_buttons[3].text() == "Reset FADEC"
    p.engine_buttons[0].click()
    qtbot.waitUntil(lambda: not p.pending and p.frame.snapshot.simulation_time_s > 0.02)
    if pause:
        p.play.click()
        settle(qtbot, p)
    assert p.frame.playing is not pause
    p.throttle.setValue(70)
    inject(qtbot, p, 0, "25")
    p.fuel_fault.click()
    settle(qtbot, p)
    assert p.frame.fuel_loss and p.frame.sensor_faults[1] != "none"
    p.charts.cursor.setText("Previous run")
    p.charts.guides[0].show()
    assert p.restart.isVisible() and p.restart.isEnabled()
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.Yes)
    p.restart.click()
    settle(qtbot, p)
    assert p.frame.snapshot.operating_state.value == "OFF"
    assert not p.frame.playing and p.frame.timing.current_tick == 0
    assert not p.frame.fuel_loss and p.frame.sensor_faults == ("none", "none")
    assert p.throttle.value() == 0 and p.demand.text() == "0 %"
    assert list(p.frame.history["times_s"]) == [0]
    assert p.charts.cursor.text() != "Previous run"
    assert not p.charts.guides[0].isVisible() and not p.charts.markers
    assert p.restart.isEnabled() and p.step.isEnabled()
    p.step.click()
    settle(qtbot, p)
    assert p.frame.timing.current_tick == 10
    assert p.frame.snapshot.operating_state.value == "OFF"
    assert p.frame.snapshot.throttle_demand == 0


def test_restart_saves_active_recording_and_clears_a_latched_fault(
    recording_dashboard, qtbot, monkeypatch
):
    p = recording_dashboard
    activate(p.scheduler, p.scheduler.findData("single-rate"))
    settle(qtbot, p)
    inject(qtbot, p, 2)
    p.record.click()
    settle(qtbot, p)
    assert p.restart.isEnabled()
    p.engine_buttons[2].click()
    qtbot.waitUntil(
        lambda: not p.pending and p.frame.snapshot.operating_state.value == "FAULT"
    )
    p.engine_buttons[3].click()
    qtbot.waitUntil(
        lambda: (
            not p.pending
            and any(e.event_type.value == "RESET_REJECTED" for e in p.frame.events)
        )
    )
    assert p.frame.playing and p.frame.recording and p.restart.isEnabled()
    assert p.frame.snapshot.operating_state.value == "FAULT"
    saved = p.frame.recording_path

    def decline(parent, title, message, *_):
        assert "recording" in message and "saved" in message
        return QMessageBox.No

    monkeypatch.setattr(QMessageBox, "question", decline)
    p.restart.click()
    assert not p.pending and p.frame.playing and p.frame.recording
    assert p.frame.snapshot.operating_state.value == "FAULT"
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Yes)
    p.restart.click()
    settle(qtbot, p)
    assert (
        p.frame.recording_path == saved
        and p.frame.summary.completion_status == "complete"
    )
    assert not p.frame.playing and p.frame.snapshot.operating_state.value == "OFF"
    assert p.frame.timing.current_tick == 0
    assert p.frame.snapshot.scheduler_preset == "single-rate"
    assert p.frame.sensor_faults == ("none", "none")
    assert p.scheduler.isEnabled()
    assert not p.frame.recording and p.inspect.isEnabled()
    assert (
        json.loads((Path(saved) / "metadata.json").read_text())["completion_status"]
        == "complete"
    )
    with (Path(saved) / "events.csv").open() as stream:
        events = [row["event_type"] for row in csv.DictReader(stream)]
    assert "RESET_REJECTED" in events and events[-1] == "RECORDING_STOPPED"


def test_plant_error_is_visible_before_queued_signals_arrive(dashboard, monkeypatch):
    p = dashboard
    message = "PathSim time mismatch"
    frames = iter([replace(p.frame, plant_error=message)])
    monkeypatch.setattr(p.session, "take", lambda: next(frames, None))
    p.refresh()
    assert p.restart.isVisible() and p.restart.isEnabled() and not p.play.isEnabled()
    assert p.notice.isVisible() and p.notice.text() == message
    # A late acknowledgement of the original Play command must not hide the failure.
    p.ack("play", "", True)
    assert p.notice.isVisible() and p.notice.text() == message


@pytest.mark.parametrize("advance", ["step", "play"])
def test_failed_live_plant_can_restart_in_place(
    recording_dashboard, qtbot, monkeypatch, advance
):
    p = recording_dashboard
    activate(p.scheduler, p.scheduler.findData("slow-controller"))
    settle(qtbot, p)
    p.throttle.setValue(70)
    inject(qtbot, p, 0, "25")
    p.record.click()
    settle(qtbot, p)
    assert p.frame.recording
    directory = Path(p.frame.recording_path)
    solver = p.session.sim.coordinator.engine_model._adapter._simulation
    # A solver reporting success without advancing is a real clock fault.
    monkeypatch.setattr(solver, "timestep", lambda *a, **kw: (True, 0.0, 1, 1, 0))
    getattr(p, advance).click()
    qtbot.waitUntil(lambda: p.frame.restart_required and not p.pending)
    assert "PathSim time mismatch" in p.notice.text()
    assert p.frame.plant_error == p.notice.text()
    assert not p.frame.recording and not p.frame.playing
    assert p.frame.summary.completion_status == "incomplete"
    assert p.inspect.isEnabled() and not p.step.isEnabled()
    assert p.status.text() == "ERROR"
    assert p.restart.isVisible() and p.restart.isEnabled() and not p.play.isEnabled()

    p.restart.click()
    settle(qtbot, p)
    assert p.session.isRunning() and not p.frame.restart_required
    assert not p.frame.playing and not p.notice.isVisible()
    assert p.frame.snapshot.simulation_time_s == 0
    assert p.frame.snapshot.operating_state.value == "OFF"
    assert p.frame.snapshot.scheduler_preset == "slow-controller"
    assert p.frame.sensor_faults == ("none", "none")
    assert p.throttle.value() == 0 and p.demand.text() == "0 %"
    assert list(p.frame.history["times_s"]) == [0]
    assert p.frame.summary.completion_status == "incomplete"
    assert Path(p.frame.recording_path) == directory
    p.engine_buttons[0].click()
    qtbot.waitUntil(lambda: p.frame.snapshot.simulation_time_s > 0.02)
    assert p.frame.snapshot.operating_state.value == "CRANKING"
    assert p.frame.snapshot.throttle_demand == 0


def test_dashboard_close_finalizes_active_recording(recording_dashboard, qtbot):
    p = recording_dashboard
    p.record.click()
    settle(qtbot, p)
    directory = Path(p.frame.recording_path)
    p.session.requestInterruption()
    assert p.session.wait(5000)
    assert (
        json.loads((directory / "metadata.json").read_text())["completion_status"]
        == "complete"
    )


def scenario(tmp_path, delay):
    return Scenario(
        scenario_id="SCN-DASHBOARD-TEST",
        name="dashboard_test",
        description="Short deterministic dashboard scenario.",
        max_duration_s=delay + 0.1,
        time_step_s=0.01,
        actions=(
            AddMarkerAction(
                action_id="complete",
                description="Complete procedure",
                trigger=AtTimeTrigger(delay),
                marker_text="dashboard scenario complete",
            ),
        ),
        requirements=(),
        configuration_overrides=(("artifact_base_directory", str(tmp_path)),),
    )


@pytest.mark.parametrize("state", ["running", "paused", "finished"])
def test_restart_returns_from_scenario_and_keeps_its_evidence(
    tmp_path, create_dashboard, qtbot, monkeypatch, state
):
    sim = DashboardSimulation(
        service=SimulationService(
            recorder=RunRecorder(RunRecorderParameters(base_directory=tmp_path))
        ),
        scenarios=(scenario(tmp_path, 0.02 if state == "finished" else 10.0),),
    )
    p = create_dashboard(sim)
    p.throttle.setValue(70)
    p.step.click()
    settle(qtbot, p)
    p.mode.setCurrentIndex(1)
    settle(qtbot, p)
    p.run_button.click()
    settle(qtbot, p)
    if state == "finished":
        qtbot.waitUntil(lambda: p.frame.result is not None)
    elif state == "paused":
        p.play.click()
        settle(qtbot, p)
    assert p.frame.playing == (state == "running")
    assert p.restart.isVisible() and p.restart.isEnabled()
    if state != "finished":

        def decline(parent, title, message, *_):
            assert "cancelled" in message and "partial results" in message
            return QMessageBox.No

        monkeypatch.setattr(QMessageBox, "question", decline)
        p.restart.click()
        assert not p.pending and p.frame.progress and not p.frame.result
        assert p.frame.playing == (state == "running")
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.Yes)
    p.restart.click()
    settle(qtbot, p)
    assert p.mode.currentData() == "manual" and p.engine.isVisible()
    assert not p.runner.isVisible() and p.engine_buttons[0].isEnabled()
    assert not p.frame.progress and not p.frame.result and not p.frame.playing
    assert p.frame.timing.current_tick == 0 and p.throttle.value() == 0
    assert p.frame.snapshot.operating_state.value == "OFF"
    with qtbot.waitSignal(p.recordingReady) as observed:
        p.inspect.click()
    directory = observed.args[0]
    report = (directory / "report.md").read_text()
    assert ("INCOMPLETE" if state == "finished" else "CANCELLED") in report
    p.record.click()
    settle(qtbot, p)
    assert p.frame.recording and Path(p.frame.recording_path) != directory
    p.record.click()
    settle(qtbot, p)
    assert p.frame.summary.completion_status == "complete"


@pytest.mark.parametrize("cancel", [False, True])
def test_dashboard_runs_scenario_live_and_restores_manual_controls(
    tmp_path, create_dashboard, qtbot, monkeypatch, cancel
):
    p = create_dashboard(
        DashboardSimulation(scenarios=(scenario(tmp_path, 10.0 if cancel else 0.02),))
    )
    p.mode.setCurrentIndex(1)
    settle(qtbot, p)
    assert p.scenario.isVisible() and not p.throttle.isEnabled()
    p.run_button.click()
    settle(qtbot, p)
    if cancel:
        assert not p.mode.isEnabled()
        monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.Yes)
        p.cancel.click()
    qtbot.waitUntil(lambda: p.frame.result is not None)
    assert p.frame.result.report_path.is_file()
    assert not p.frame.playing
    assert (
        "CANCELLED" in p.scenario_detail.text()
        if cancel
        else "INCOMPLETE" in p.scenario_detail.text()
    )
    assert p.inspect.isEnabled()
    p.mode.setCurrentIndex(0)
    settle(qtbot, p)
    assert p.engine_buttons[0].isEnabled() and p.throttle.isEnabled()
    assert p.frame.progress is None
