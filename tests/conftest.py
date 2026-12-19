"""Run desktop tests without a display and never touch personal preferences."""

import os
from tempfile import TemporaryDirectory

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PYTEST_QT_API", "pyside6")
os.environ.setdefault("PYQTGRAPH_QT_LIB", "PySide6")


def pytest_configure(config):
    # Set this before collection imports the built-in campaign definitions.
    data = TemporaryDirectory(prefix="mini-fadec-tests-")
    env = pytest.MonkeyPatch()
    env.setenv("MINI_FADEC_DATA_DIR", data.name)
    config.add_cleanup(data.cleanup)
    config.add_cleanup(env.undo)


@pytest.fixture
def settings(tmp_path):
    from PySide6.QtCore import QSettings

    return QSettings(str(tmp_path / "test.ini"), QSettings.IniFormat)


@pytest.fixture
def workbench(qtbot, tmp_path, settings, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from simulation.application.workbench_model import WorkbenchModel
    from simulation.ui.shell import VerificationWorkbench

    window = VerificationWorkbench(WorkbenchModel(tmp_path), settings=settings)
    qtbot.addWidget(window)
    window.show()
    qtbot.waitUntil(lambda: window.live.frame is not None)
    yield window
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.Yes)
    window.close()
    qtbot.waitUntil(lambda: window.closing, timeout=30000)
