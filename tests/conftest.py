"""Run desktop tests without a display and never touch personal preferences."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PYTEST_QT_API", "pyside6")
os.environ.setdefault("PYQTGRAPH_QT_LIB", "PySide6")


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
