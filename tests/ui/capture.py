"""Capture actual workbench windows from a local, verified campaign package."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from simulation.application.workbench_model import WorkbenchModel
from simulation.campaigns.config import CAMPAIGNS
from simulation.paths import data_root
from simulation.ui.shell import NAVIGATION, VerificationWorkbench


def wait_for(predicate, timeout=60):
    deadline = monotonic() + timeout
    while not predicate():
        if monotonic() > deadline:
            raise TimeoutError("The live or evidence worker did not finish in time")
        QTest.qWait(40)


def capture(window, destination, name):
    for w, h in ((1366, 768), (1920, 1080)):
        window.resize(w, h)
        QTest.qWait(150)
        if (window.width(), window.height()) != (w, h):
            raise RuntimeError(f"Unable to fit {name} into {w} × {h}")
        folder = destination / f"{w}x{h}"
        folder.mkdir(parents=True, exist_ok=True)
        pixmap = window.grab()
        if not pixmap.save(str(folder / f"{name}.png")):
            raise OSError(folder)
        preview = destination / "preview"
        preview.mkdir(exist_ok=True)
        pixmap.scaledToWidth(1000, Qt.SmoothTransformation).save(
            str(preview / f"{name}-{w}.png")
        )
    print(f"Captured {name}", flush=True)


def inspect(window, output, second):
    window.show()
    wait_for(lambda: window.live.frame is not None)
    window.buttons["Live simulation"].click()
    window.live.engine_buttons[0].click()
    wait_for(lambda: window.live.frame.snapshot.operating_state.value == "IDLE")
    window.live.throttle.setValue(70)
    start = window.live.frame.snapshot.simulation_time_s
    wait_for(lambda: window.live.frame.snapshot.simulation_time_s > start + 6)
    window.live.play.click()
    wait_for(lambda: not window.live.frame.playing and not window.live.pending)

    overshoot = "FADEC-SPD-003"
    for i, (page, _, _) in enumerate(NAVIGATION, 1):
        window.buttons[page].click()
        if page == "Test cases":
            window.cases.tests.choose("test", "TC-SPD-002")
        elif page == "Traceability":
            window.trace.requirements.choose("requirement", overshoot)
        elif page == "Signal analysis":
            if window.trace.inspect.isEnabled():
                window.trace.investigate()
                window.reports.investigate.click()
            else:
                window.analysis.select_run(window.model.run_index)
            wait_for(lambda: window.loading is None)
            if not window.analysis.records:
                raise RuntimeError(window.log.toPlainText())
        if window.stack.currentWidget() != window.pages[page]:
            raise RuntimeError(f"Navigation failed for {page}")
        capture(window, output, f"{i:02d}-" + page.lower().replace(" ", "-"))

    window.go("Live simulation")
    for tab in range(1, window.live.tabs.count()):
        window.live.tabs.setCurrentIndex(tab)
        capture(window, output, "live-" + window.live.tabs.tabText(tab).lower())
    window.live.tabs.setCurrentIndex(0)
    window.toggle_console()
    capture(window, output, "live-console")
    window.toggle_console()
    window.live.mode.setCurrentIndex(1)
    wait_for(lambda: not window.live.pending)
    capture(window, output, "live-scenario")
    window.live.mode.setCurrentIndex(0)
    wait_for(lambda: not window.live.pending)
    if second:
        window.go("Signal analysis")
        window.analysis.pin.click()
        window.load(second)
        wait_for(lambda: window.loading is None)
        window.go("Traceability")
        window.trace.requirements.choose("requirement", overshoot)
        window.trace.investigate()
        window.reports.investigate.click()
        wait_for(lambda: window.loading is None)
        if len(window.analysis.records) != 2:
            raise RuntimeError(window.log.toPlainText())
        capture(window, output, "compare")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="A complete JetCat regression package")
    parser.add_argument(
        "--compare", type=Path, help="The corresponding standard package"
    )
    parser.add_argument("--output", type=Path, default=data_root() / "ui" / "after")
    args = parser.parse_args()
    app = QApplication.instance() or QApplication(["Mini-FADEC capture"])
    model = WorkbenchModel(args.package.parent, CAMPAIGNS["standard"])
    model.open(args.package)
    with TemporaryDirectory() as tmp:
        cfg = QSettings(str(Path(tmp) / "preferences.ini"), QSettings.IniFormat)
        window = VerificationWorkbench(model, settings=cfg)
        try:
            inspect(window, args.output, args.compare)
        finally:
            window.close()
            wait_for(lambda: window.closing)
            app.processEvents()


if __name__ == "__main__":
    main()
