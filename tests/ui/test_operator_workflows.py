"""Exercise operator workflows with the real Qt models, worker and evidence files."""

import json
from pathlib import Path

import pytest
from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtWidgets import QFileDialog

from simulation.campaigns.config import CAMPAIGNS, load_campaign
from simulation.campaigns.evidence import inspect_package
from simulation.test_cases import SCRIPT_DIR
from simulation.ui.review import ScriptPreview
from simulation.verification.baseline import fadec_control_requirements_baseline


def test_read_search_and_follow_all_requirements(workbench):
    w = workbench
    w.buttons["Traceability"].click()
    trace = w.trace
    table = trace.requirements
    definitions = fadec_control_requirements_baseline().to_dict()
    assert table.proxy.rowCount() == len(definitions["requirements"]) == 26
    for requirement in definitions["requirements"]:
        assert table.choose("requirement", requirement["requirement_id"])
        text = trace.details.toPlainText()
        for key in (
            "statement",
            "rationale",
            "acceptance_criteria",
            "source",
            "verification_method",
            "category",
            "criticality",
            "coverage",
        ):
            assert requirement[key] in text
        for key in (
            "planned_test_case_ids",
            "scenario_ids",
            "executable_requirement_ids",
            "applicability",
        ):
            assert all(value in text for value in requirement[key])
        assert all(
            link["requirement"] == requirement["requirement_id"]
            for link in trace.links.model.rows
        )
    table.query.setText("ordered states prevent")
    assert table.current()["requirement"] == "FADEC-OPS-001"
    trace.source.setCurrentIndex(1)
    assert w.result.text() == "REFERENCE ONLY"
    assert table.proxy.rowCount() == 6
    assert table.choose("requirement", "EMR-006")
    assert "Superseded" in trace.details.toPlainText()
    assert not trace.inspect.isEnabled() and not trace.case.isEnabled()
    assert not trace.links.isVisible() and not table.filter.isVisible()
    w.go("Test cases")
    w.cases.tests.choose("test", "TC-SPD-002")
    w.cases.trace.click()
    assert not trace.historical
    assert {
        table.proxy.index(row, 0).data() for row in range(table.proxy.rowCount())
    } == {"FADEC-SPD-002", "FADEC-SPD-003"}


def test_preview_the_selected_script_and_follow_a_shared_procedure(workbench, qtbot):
    workbench.go("Test cases")
    cases = workbench.cases
    assert cases.tests.choose("test", "TC-ACC-001")
    assert "simulation/test_cases/tc_acc_001.py" in cases.details.toPlainText()
    cases.script.click()
    preview = cases.findChild(ScriptPreview)
    assert preview.isVisible() and preview.source.isReadOnly()
    assert preview.files.currentText() == "tc_acc_001.py"
    assert "tc_spd_002.py" in preview.source.toPlainText()
    preview.files.setCurrentText("tc_spd_002.py")
    assert preview.source.toPlainText() == (SCRIPT_DIR / "tc_spd_002.py").read_text()
    assert "set_throttle(" in preview.source.toPlainText()
    qtbot.keyClick(preview, Qt.Key_Escape)
    cases.tests.query.setText("no such test")
    assert not cases.script.isEnabled()


def test_check_filter_save_reload_and_run_a_custom_campaign(
    workbench, qtbot, tmp_path, monkeypatch
):
    w = workbench
    w.go("Test cases")
    c = w.cases
    t = c.tests
    t.view.sortByColumn(0, Qt.DescendingOrder)
    ids = ("TC-START-001", "TC-START-002")
    for test in reversed(ids):
        t.query.setText(test)
        assert t.current()["test"] == test
        qtbot.keyClick(t.view, Qt.Key_Space)
        assert t.proxy.index(0, 0).data(Qt.CheckStateRole) == Qt.Checked
    t.query.setText("nothing visible")
    assert c.selected_ids() == ids and c.plan.isEnabled()
    c.name.setText("start-checks")
    c.plan.click()
    p = w.campaigns
    assert w.stack.currentWidget() == p
    assert w.model.campaign.test_cases == ids
    assert all(tid in p.validation.text() for tid in ids)
    assert p.runs.model.rowCount() == 2

    file = tmp_path / "custom.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(file), ""))
    p.save.click()
    assert load_campaign(str(file)).test_cases == ids
    assert "output" not in json.loads(file.read_text())
    p.form(CAMPAIGNS["standard"])
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(file), ""))
    p.file.click()
    assert w.model.campaign.campaign_id == "start-checks"
    assert w.model.root == tmp_path
    p.run.click()
    assert w.model.busy and not p.save.isEnabled()
    qtbot.waitUntil(lambda: not w.model.busy, timeout=60000)
    assert w.model.status == "PASS"
    package = w.model.directory
    assert json.loads((package / "campaign.json").read_text())["test_cases"] == list(
        ids
    )
    assert len(inspect_package(package)["runs"]) == 2
    w.overview.history()
    assert w.overview.packages.current()["profile"] == "jetcat-p1000-pro"
    # Evidence review must keep using the package's own requirement definitions.
    monkeypatch.setattr(
        "simulation.application.workbench_model.fadec_control_requirements_baseline",
        lambda: pytest.fail("Used today's baseline for a saved package"),
    )
    w.trace.update_data()
    assert w.trace.requirements.choose("requirement", "FADEC-START-001")
    assert w.trace.requirements.current()["verdict"] == "PASS"
    assert w.trace.inspect.isEnabled()
    assert c.selected_ids() == ids
    c.clear.click()
    assert not c.selected_ids() and not c.plan.isEnabled()


def test_extended_selection_deduplicates_scenarios_and_rejects_bad_ids(workbench):
    w = workbench
    w.go("Test cases")
    c = w.cases
    t = c.tests
    sm = t.view.selectionModel()
    sm.clearSelection()
    for i in (0, 1):
        sm.select(
            t.proxy.index(i, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows
        )
    assert c.selected_ids() == ("TC-OPS-001", "TC-OPS-002")
    previous = w.model.campaign
    for name in ("bad id", "standard"):
        c.name.setText(name)
        c.plan.click()
        assert w.model.campaign == previous
    c.name.clear()
    c.plan.click()
    assert w.model.campaign.campaign_id == "custom"
    assert w.model.campaign.test_cases == ("TC-OPS-001", "TC-OPS-002")
    assert len(w.model.plan.tests) > 2
    assert len({r.scenario_id for r in w.model.plan.executions}) == len(
        w.model.plan.executions
    )
    w.go("Test cases")
    t.query.setText("TC-START")
    c.visible.click()
    assert c.selected_ids() == ("TC-START-001", "TC-START-002")
    t.query.clear()
    c.visible.click()
    assert len(c.selected_ids()) == 24
    c.plan.click()
    assert len(w.model.campaign.test_cases) == 24
    assert len(w.model.plan.tests) == 24
    with pytest.raises(ValueError):
        w.model.select_tests(())
    with pytest.raises(ValueError):
        w.model.select_tests(("TC-OPS-001", "TC-OPS-001"))


def test_campaign_switches_engines_without_changing_the_speed_test_or_software(
    workbench,
):
    p = workbench.campaigns
    workbench.go("Test campaigns")
    p.preset.setCurrentIndex(p.preset.findData("engine-response"))
    p.preset.activated.emit(p.preset.currentIndex())
    first = workbench.model.plan
    assert p.engine.isEnabled() and not p.plant.isEnabled()
    p.engine.setCurrentIndex(p.engine.findData("jetcat-p550-pro"))
    p.engine.activated.emit(p.engine.currentIndex())
    second = workbench.model.plan
    assert p.run.isEnabled() and "Comparison only" in p.validation.text()
    assert first.campaign.engine_profile == "jetcat-p1000-pro"
    assert second.campaign.engine_profile == "jetcat-p550-pro"
    assert first.executions == second.executions
    assert first.profile.fadec_calibration == second.profile.fadec_calibration
    assert (
        first.profile.engine_definition.plant != second.profile.engine_definition.plant
    )
    assert workbench.config.data["compatibility_issues"]
    assert workbench.live.frame.profile == "jetcat-p1000-pro"


def test_live_manual_setup_faults_steps_and_recording(workbench, qtbot):
    w = workbench
    w.go("Live simulation")
    p = w.live

    def settle():
        qtbot.waitUntil(lambda: not p.pending)
        assert not p.notice.isVisible(), p.notice.text()

    p.setup_button.click()
    assert p.tabs.currentIndex() == 2
    assert not p.plant.isEnabled() and p.profile.isEnabled()
    assert p.profile.currentData() == "jetcat-p1000-pro"
    assert p.plant.currentData() == "pathsim_greybox_v1"
    for field in (p.scheduler,):
        index = (field.currentIndex() + 1) % field.count()
        target = field.itemData(index)
        assert field.isEnabled()
        field.setCurrentIndex(index)
        field.activated.emit(index)
        settle()
        assert field.currentData() == target
    assert p.frame.profile == p.profile.currentData()
    assert p.frame.snapshot.plant_model_id == p.plant.currentData()
    assert p.frame.snapshot.scheduler_preset == p.scheduler.currentData()
    p.faults_button.click()
    assert p.tabs.currentIndex() == 1
    for channel in range(2):
        p.channel.setCurrentIndex(channel)
        for i, prefix in enumerate(
            ("bias", "stuck", "dropout", "forced value", "noise", "drift")
        ):
            p.fault_kind.setCurrentIndex(i)
            p.inject.click()
            settle()
            assert p.frame.sensor_faults[channel].startswith(prefix)
            assert prefix in p.current_fault.text()
            assert p.frame.snapshot.simulation_time_s == 0
    p.clear.click()
    settle()
    assert (
        p.frame.sensor_faults[0].startswith("drift")
        and p.frame.sensor_faults[1] == "none"
    )
    p.clear_all.click()
    settle()
    assert p.frame.sensor_faults == ("none", "none")

    p.record.click()
    settle()
    assert not any(field.isEnabled() for field in p.config)
    assert "Stop recording" in p.setup_hint.text()
    p.marker.setText("before simulated fuel loss")
    p.add_marker.click()
    settle()
    p.fuel_fault.click()
    settle()
    assert p.frame.fuel_loss
    p.step.click()
    settle()
    assert not p.frame.playing and p.frame.snapshot.simulation_time_s > 0
    assert p.frame.snapshot.fuel_delivery_fault_active
    p.fuel_fault.click()
    settle()
    assert not p.frame.fuel_loss
    p.record.click()
    settle()
    assert (
        "before simulated fuel loss"
        in (Path(p.frame.recording_path) / "events.csv").read_text()
    )
    p.engine_buttons[0].click()
    qtbot.waitUntil(lambda: p.frame.snapshot.operating_state.value != "OFF")
    assert not any(field.isEnabled() for field in p.config)
    assert not p.step.isEnabled() and p.inject.isEnabled()
