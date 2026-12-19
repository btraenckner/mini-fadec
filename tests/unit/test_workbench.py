"""Exercise the service-backed desktop and its cooperative cancellation path."""

import pytest
from PySide6.QtWidgets import QMessageBox

from simulation.campaigns.config import CAMPAIGNS
from simulation.ui.shell import NAVIGATION


def test_select_plan_execute_browse_and_export(workbench, qtbot, tmp_path):
    view = workbench
    model = view.model
    assert model.status == "NOT_RUN"
    model.cycle("plant")
    assert model.model_information()["plant"]["plant_model_id"] == "pathsim_greybox_v1"
    model.cycle("profile")
    model.configure(CAMPAIGNS["smoke"])
    view.go("Test cases")
    assert view.cases.tests.choose("test", "TC-START-001")
    view.cases.plan.click()
    assert model.campaign.test_cases == ("TC-START-001",)
    assert view.stack.currentWidget() == view.campaigns
    view.campaigns.run.click()
    assert model.busy and not view.live.isEnabled()
    with pytest.raises(RuntimeError, match="active"):
        model.cycle("campaign")
    qtbot.waitUntil(lambda: not model.busy, timeout=60000)
    assert model.status == "PASS"
    assert model.summary["coverage"]["verdicts"]["NOT_RUN"] == 25
    for name, _, _ in NAVIGATION:
        view.buttons[name].click()
        assert view.stack.currentWidget() == view.pages[name]
    view.go("Evidence")
    assert view.reports.checks.choose("requirement_id", "REQ-START-HOT-FUEL-CUTOFF")
    view.reports.investigate.click()
    qtbot.waitUntil(lambda: view.loading is None)
    assert view.analysis.check.currentData() == "REQ-START-HOT-FUEL-CUTOFF"
    view.analysis.export.click()
    qtbot.waitUntil(lambda: view.loading is None)
    assert list((tmp_path / "plots").glob("*.png"))
    model.pinned = model.recording()
    model.configure(CAMPAIGNS["smoke"])
    assert model.status == "NOT_RUN"
    view.browse_relative(1)
    qtbot.waitUntil(lambda: view.loading is None)
    assert model.status == "PASS"
    assert len(model.comparison()) == 1


def test_cancel_is_cooperative_without_blocking_figure_callbacks(
    workbench, qtbot, monkeypatch
):
    view = workbench
    view.campaigns.form(CAMPAIGNS["standard"])
    view.go("Test campaigns")
    view.campaigns.run.click()
    assert view.model.busy
    view.go("Traceability")
    assert view.trace.isVisible()
    view.go("Test campaigns")
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.No)
    view.campaigns.cancel.click()
    assert view.model.status == "RUNNING"
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.Yes)
    view.campaigns.cancel.click()
    assert view.model.status == "CANCELLING"
    qtbot.waitUntil(lambda: not view.model.busy, timeout=60000)
    assert view.model.status == "CANCELLED"
    assert view.model.summary["runs"][-1]["verdict"] == "NOT_RUN"
    assert view.result.text() == "CANCELLED"
    assert view.live.isEnabled()
