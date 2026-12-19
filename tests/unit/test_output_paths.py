"""Generated output stays separate from the source checkout."""

from pathlib import Path

from simulation.application.live_dashboard import LiveEngineDashboard
from simulation.application.workbench_model import WorkbenchModel
from simulation.campaigns.config import Campaign
from simulation.paths import data_root, example_plot
from simulation.telemetry.recorder import RunRecorderParameters


def test_output_defaults_and_overrides(monkeypatch, tmp_path):
    monkeypatch.delenv("MINI_FADEC_DATA_DIR", raising=False)
    assert data_root() == Path.home() / "Mini-FADEC Data"
    root = tmp_path / "my data"
    monkeypatch.setenv("MINI_FADEC_DATA_DIR", str(root))
    campaign = Campaign(
        "sample", "check", "0.1.0", "0.1.0", test_cases=("TC-START-001",)
    )
    model = WorkbenchModel()
    try:
        assert model.root == root / "campaigns"
        assert model.campaign.output == campaign.output == str(model.root)
        assert RunRecorderParameters().base_directory == root / "runs"
        assert not root.exists()
        plot = example_plot("pathsim/example.png")
        assert plot.parent == root / "plots" / "examples" / "pathsim"
        assert plot.parent.is_dir()
    finally:
        model.close()
    model = WorkbenchModel(tmp_path / "user-chosen")
    try:
        assert model.campaign.output == str(tmp_path / "user-chosen")
    finally:
        model.close()


def test_dashboard_close_does_not_save_unrequested_images(
    qtbot, settings, monkeypatch, tmp_path
):
    root = tmp_path / "local"
    monkeypatch.setenv("MINI_FADEC_DATA_DIR", str(root))
    dashboard = LiveEngineDashboard(settings=settings)
    qtbot.addWidget(dashboard)
    dashboard.show()
    qtbot.waitUntil(lambda: dashboard.live.frame is not None)
    dashboard.close()
    qtbot.waitUntil(lambda: dashboard.closing)
    assert not list(root.rglob("*.png"))
    assert not dashboard.result_path.exists()
