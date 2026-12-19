"""Compatibility entry for the live workspace in the native application."""

from pathlib import Path
from uuid import uuid4

from PySide6.QtWidgets import QApplication

from simulation.application.dashboard_model import DashboardSimulation
from simulation.ui.shell import VerificationWorkbench


class LiveEngineDashboard(VerificationWorkbench):
    """Start the shared shell on the live page with its own operator session."""

    def __init__(
        self,
        dashboard_simulation: DashboardSimulation | None = None,
        *,
        refresh_interval_s: float = 0.1,
        history_window_s: float = 60.0,
        result_path: Path | str | None = None,
        settings=None,
    ):
        app = QApplication.instance() or QApplication(["Mini-FADEC"])
        super().__init__(simulation=dashboard_simulation, settings=settings)
        self._app = app
        self.result_path = (
            Path(result_path)
            if result_path
            else self.model.root / "live" / f"{uuid4().hex}.png"
        )
        self.live.timer.setInterval(max(50, int(refresh_interval_s * 1000)))
        self.live.window_s = history_window_s
        self.go("Live simulation")
        self.save_result = result_path is not None
        self.start()

    def start(self):
        self.live.send("play", True)

    def save_figure(self):
        self.result_path.parent.mkdir(exist_ok=True, parents=True)
        if self.result_path.exists():
            raise FileExistsError(self.result_path)
        if not self.grab().save(str(self.result_path), "PNG"):
            raise OSError("Unable to save dashboard view")

    def close(self, *, save_result=None):
        if save_result is not None:
            self.save_result = save_result
        return super().close()

    def before_shutdown(self):
        if self.save_result:
            try:
                self.save_figure()
            except OSError as error:
                self.note(str(error), True)
