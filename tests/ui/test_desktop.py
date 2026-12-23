"""Cross-workspace behaviour and failure handling on the Qt event loop."""

import json

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from simulation.application.factory import create_application
from simulation.telemetry.recorder import RunRecorder, RunRecorderParameters
from simulation.ui.design import STATUS
from simulation.ui.shell import NAVIGATION
from simulation.ui.widgets import Table


def test_startup_resize_native_navigation_and_persistent_settings(
    workbench, settings, qtbot
):
    v = workbench
    assert v.stack.currentWidget() == v.overview
    assert v.result.text() == "NOT RUN"
    assert v.overview.packages.empty.isVisible()
    for width, height in [(1366, 768), (1920, 1080)]:
        v.resize(width, height)
        for name, _, _ in NAVIGATION:
            qtbot.mouseClick(v.buttons[name], Qt.LeftButton)
            QApplication.processEvents()
            assert v.stack.currentWidget().isVisible()
            assert v.buttons[name].isChecked()
            assert (v.width(), v.height()) == (width, height)
            assert v.pages[name].width() >= width - 230
            for table in v.stack.currentWidget().findChildren(Table):
                if table.filter.isVisible():
                    assert (
                        table.filter.width()
                        > table.filter.fontMetrics().horizontalAdvance("NOT EVALUATED")
                    )
    v.preferences.interval.setValue(250)
    v.preferences.history.setValue(12)
    assert v.live.timer.interval() == 250
    assert settings.value("history", type=int) == 12
    v.console_button.click()
    assert v.console.isVisible()
    v.toggle_console()
    v.close()
    qtbot.waitUntil(lambda: v.closing)
    assert not v.live.session.isRunning() and not v.tick.isActive()
    assert settings.contains("panel/Live simulation/0")


def test_filter_sort_copy_and_navigate_by_identifier(workbench):
    w = workbench
    w.go("Traceability")
    table = w.trace.requirements
    table.view.sortByColumn(0, Qt.DescendingOrder)
    table.query.setText("FADEC-SPD-003")
    assert table.proxy.rowCount() == 1
    assert table.current()["requirement"] == "FADEC-SPD-003"
    table.copy()
    assert QApplication.clipboard().text() == "FADEC-SPD-003"
    w.trace.case.click()
    assert w.cases.tests.current()["test"] == "TC-SPD-002"
    assert "Acceptance criteria" in w.cases.details.toPlainText()
    w.cases.tests.query.setText("not-in-catalogue")
    assert w.cases.tests.empty.isVisible() and not w.cases.plan.isEnabled()
    w.cases.tests.query.clear()
    assert w.cases.tests.proxy.rowCount() > 0


def test_invalid_seeds_disabled_until_valid_plan_and_duplicate_execution_blocked(
    workbench, qtbot
):
    v = workbench
    v.go("Test campaigns")
    p = v.campaigns
    p.seeds.setText("-1")
    p.seeds.editingFinished.emit()
    assert p.seeds.property("invalid") and not p.run.isEnabled()
    assert "non-negative" in p.validation.text()
    v.start_campaign()
    assert not v.model.busy
    p.seeds.setText("0, 4")
    p.seeds.editingFinished.emit()
    assert p.run.isEnabled() and v.model.campaign.seeds == (0, 4)
    v.live.send("play", True)
    qtbot.waitUntil(lambda: v.live.frame.playing and not v.live.pending)
    p.run.click()
    assert not v.model.busy and "Pause manual" in v.log.toPlainText()


def test_missing_recording_and_bad_package_fail_closed(workbench, tmp_path, qtbot):
    w = workbench
    missing = tmp_path / "missing"
    w.review_recording(missing)
    qtbot.waitUntil(lambda: w.loading is None)
    assert w.analysis.info.text() and not w.analysis.export.isEnabled()
    assert w.console.isVisible() and "ERROR" in w.log.toPlainText()
    assert w.result.text() == "NOT RUN"
    w.load(missing)
    qtbot.waitUntil(lambda: w.loading is None)
    assert w.model.summary is None and w.open_button.isEnabled()


def record(tmp_path, name, complete, profile=None):
    service = create_application(
        engine_profile=profile,
        recorder=RunRecorder(RunRecorderParameters(base_directory=tmp_path)),
    )
    path = service.start_recording(name)
    service.request_start()
    for _ in range(25):
        service.step()
    service.stop_recording(completed=complete)
    return path


def test_compare_pin_and_event_cursor_on_recorded_samples(workbench, tmp_path, qtbot):
    w = workbench
    p = w.analysis
    first = record(tmp_path, "first", True)
    second = record(tmp_path, "second", False, "jetcat-p550-pro")
    w.review_recording(first)
    qtbot.waitUntil(lambda: w.loading is None)
    p.pin.click()
    w.review_recording(second)
    qtbot.waitUntil(lambda: w.loading is None)
    assert "Incomplete recording" in p.issues.text()
    assert len(p.records) == len(p.charts.lines) == 2
    labels = [label.text for _, label in p.charts.plots[0].getPlotItem().legend.items]
    assert labels == ["R1  JetCat P1000-PRO", "R2  JetCat P550-PRO"]
    assert all(r.engine_label in p.info.text() for r in p.records)
    assert w.result.text() != "PASS"
    p.align.setCurrentIndex(p.align.findData("STARTUP_REQUESTED"))
    p.draw()
    for i, rec in enumerate(p.records, 1):
        xs, ys = p.charts.lines[i][0].getData()
        np.testing.assert_equal(xs, rec.times - rec.origin("STARTUP_REQUESTED"))
        np.testing.assert_equal(ys, rec.values(p.signal.currentData()))
    assert p.charts.markers
    p.mark.click()
    assert not p.charts.markers
    p.pin.click()
    assert len(p.records) == 1
    p.select_run(None)
    assert not p.charts.plots and not p.records


def test_partial_files_cannot_advertise_a_success(workbench, tmp_path, qtbot):
    path = record(tmp_path, "partial", False)
    (path / "requirements.json").write_text(json.dumps({"overall_result": "PASS"}))
    workbench.review_recording(path)
    qtbot.waitUntil(lambda: workbench.loading is None)
    assert workbench.result.text() == "INCOMPLETE"
    assert "Incomplete recording" in workbench.analysis.issues.text()


def test_close_confirms_cancellation_and_waits_for_artifacts(
    workbench, monkeypatch, qtbot
):
    w = workbench
    w.start_campaign()
    assert w.model.busy
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.No)
    assert not w.close() and not w.stopping
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.Yes)
    w.close()
    qtbot.waitUntil(lambda: w.closing, timeout=60000)
    assert (w.model.directory / "checksums.json").is_file()
    assert w.model.status == "CANCELLED" and not w.live.session.isRunning()


@pytest.mark.parametrize(
    "verdict",
    [
        "PASS",
        "FAIL",
        "ERROR",
        "WARNING",
        "RUNNING",
        "INCOMPLETE",
        "NOT_EVALUATED",
        "NOT_RUN",
        "NOT_APPLICABLE",
    ],
)
def test_verdict_labels_and_icons_are_independent_of_color(qtbot, verdict):
    table = Table([("v", "Verdict", 180)], search="Filter", filter_key="v")
    qtbot.addWidget(table)
    table.replace([{"v": verdict}, {"v": "OTHER"}])
    table.filter.setCurrentIndex(table.filter.findData(verdict))
    assert table.proxy.rowCount() == 1
    index = table.proxy.index(0, 0)
    assert index.data() == verdict.replace("_", " ")
    assert not index.data(Qt.DecorationRole).isNull()
    assert index.data(Qt.ForegroundRole).name().upper() == STATUS[verdict][0]


def test_follow_jetcat_overshoot_from_requirement_to_native_samples(workbench, qtbot):
    v = workbench
    v.campaigns.select_case("TC-SPD-002")
    plant = v.campaigns.plant
    assert plant.currentData() == "pathsim_greybox_v1" and not plant.isEnabled()
    v.campaigns.run.click()
    qtbot.waitUntil(lambda: not v.model.busy, timeout=90000)
    assert v.model.status == "PASS"
    v.go("Traceability")
    assert v.trace.requirements.choose("requirement", "FADEC-SPD-003")
    assert v.trace.requirements.current()["verdict"] == "PASS"
    assert v.trace.links.current()["margin"] > 0
    v.trace.inspect.click()
    assert v.stack.currentWidget() == v.reports
    row = v.reports.checks.current()
    assert row["requirement_id"] == "REQ-TRANSIENT-OVERSHOOT"
    v.reports.investigate.click()
    qtbot.waitUntil(lambda: v.loading is None, timeout=20000)
    p = v.analysis
    assert v.result.text() == "PASS"
    assert p.criteria.current()["id"] == row["requirement_id"]
    assert p.signal.currentData() == "validated_rotor_speed_rpm"
    assert p.events.model.rowCount() and p.charts.markers
    assert (
        p.charts.plots[0]
        .getPlotItem()
        .legend.items[1][1]
        .text.startswith("R1 Overshoot limit")
    )
    assert p.criteria.current()["measured"] == row["value"]


def test_live_export_uses_the_selected_path(workbench, monkeypatch, tmp_path, qtbot):
    from PySide6.QtWidgets import QFileDialog

    dest = tmp_path / "operator.png"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(dest), "PNG"))
    workbench.go("Live simulation")
    live = workbench.live
    live.play.click()
    qtbot.waitUntil(lambda: live.frame.snapshot.simulation_time_s > 0.1)
    live.charts.export(workbench.note)
    assert dest.read_bytes().startswith(b"\x89PNG")
    assert "operator.png" in workbench.log.toPlainText()
