"""One-window macOS interview presentation using the actual Mini-FADEC workbench.

Run with Start Mini-FADEC.command from this directory. The slides use the PDF.
The presenter can replay one recorded check and queue two standard engine plans.
Live commands and new campaign executions always require operator action.
"""

import ctypes as C
import math
import os
from dataclasses import dataclass, replace
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QRectF, QSettings, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import QApplication, QPushButton, QStackedWidget, QWidget

from simulation.application.workbench_model import WorkbenchModel
from simulation.campaigns.config import CAMPAIGNS
from simulation.campaigns.evidence import inspect_package, read_object
from simulation.paths import data_root
from simulation.scenarios.actions import ActionExecutionStatus, ActionResult
from simulation.tools.analysis import load_recording
from simulation.ui.shell import VerificationWorkbench
from simulation.verification.evaluators import (
    NumericSignal,
    OvershootRequirementEvaluator,
)
from simulation.verification.requirements import EvaluationContext

DECK = Path(__file__).with_name("Mini-FADEC.pdf")
CUES = (4, 5, 6, 7, 8, 10)
CLOSE_SLIDE = 14
REQUIREMENT = "FADEC-SPD-003"
CASE = "TC-SPD-002"
SCENARIO = "SCN-TRANSIENT-001"
LARGE, SMALL = "jetcat-p1000-pro", "jetcat-p550-pro"
CHECK = "REQ-TRANSIENT-OVERSHOOT"


class MacDeck:
    """Render the accompanying vector PDF via macOS, with no extra Python wheels."""

    def __init__(self, path):
        ptr, dbl, n = C.c_void_p, C.c_double, C.c_size_t
        cg = C.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        cf = C.CDLL(
            "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
        )

        def bind(lib, name, result, *argtypes):
            fn = getattr(lib, name)
            fn.restype = result
            fn.argtypes = list(argtypes)
            return fn

        url_for = bind(
            cf,
            "CFURLCreateFromFileSystemRepresentation",
            ptr,
            ptr,
            C.c_char_p,
            n,
            C.c_bool,
        )
        path = os.fsencode(path)
        url = url_for(None, path, len(path), False)
        self.doc = bind(cg, "CGPDFDocumentCreateWithURL", ptr, ptr)(url)
        bind(cf, "CFRelease", None, ptr)(url)
        if not self.doc:
            raise ValueError("The PDF could not be opened.")
        self.count = bind(cg, "CGPDFDocumentGetNumberOfPages", n, ptr)(self.doc)
        self.page = bind(cg, "CGPDFDocumentGetPage", ptr, ptr, n)
        self.colorspace = bind(cg, "CGColorSpaceCreateDeviceRGB", ptr)()
        self.make = bind(
            cg, "CGBitmapContextCreate", ptr, ptr, n, n, n, n, ptr, C.c_uint32
        )
        self.scale = bind(cg, "CGContextScaleCTM", None, ptr, dbl, dbl)
        self.draw = bind(cg, "CGContextDrawPDFPage", None, ptr, ptr)
        self.release = bind(cg, "CGContextRelease", None, ptr)
        self.close_pdf = bind(cg, "CGPDFDocumentRelease", None, ptr)
        self.close_rgb = bind(cg, "CGColorSpaceRelease", None, ptr)

    def render(self, number, width):
        height = round(width * 9 / 16)
        image = QImage(width, height, QImage.Format_RGBA8888_Premultiplied)
        image.fill(0xFFFFFFFF)
        ctx = self.make(
            C.addressof(C.c_char.from_buffer(image.bits())),
            width,
            height,
            8,
            image.bytesPerLine(),
            self.colorspace,
            1,
        )
        if not ctx:
            raise RuntimeError("No slide graphics context")
        try:
            self.scale(ctx, width / 960, height / 540)
            self.draw(ctx, self.page(self.doc, number))
        finally:
            self.release(ctx)
        return image

    def close(self):
        if self.doc:
            self.close_pdf(self.doc)
            self.close_rgb(self.colorspace)
            self.doc = None


def step_run(path):
    summary = inspect_package(path)
    run = next(
        (
            r
            for r in summary["runs"]
            if r["scenario_id"] == SCENARIO
            and r["execution"] == "COMPLETED"
            and r["seed"] == 0
        ),
        None,
    )
    if run is None:
        raise ValueError(f"No completed reference step in {path.name}.")
    record = load_recording(path / run["directory"])
    if record.definitions[CHECK].get("target") != 48_750 or record.warnings:
        raise ValueError(
            "Check the recorded target and sample coverage before presenting."
        )
    return path, summary, run, record


def reference_step(root, path):
    if path:
        return step_run(path)
    for pattern in (
        "*_engine-response_31d5511fdf",
        "*_TC-SPD-002_*",
        "*_engine-response_*",
    ):
        for candidate in sorted(root.glob(pattern), reverse=True):
            try:
                if read_object(candidate / "campaign.json")["engine_profile"] == LARGE:
                    return step_run(candidate)
            except (OSError, KeyError, ValueError):
                continue
    raise ValueError("Run TC-SPD-002 on the P1000 with seed 0 first.")


def recorded_pair(root, paths=None):
    """Use only two completed, matching engine-response packages."""
    if paths:
        candidates = [paths]
    else:
        saved = sorted(root.glob("*_engine-response_*"), reverse=True)
        saved.sort(key=lambda p: not p.name.endswith(("31d5511fdf", "d1ebbeaa89")))
        groups = {LARGE: [], SMALL: []}
        for path in saved:
            try:
                profile = read_object(path / "campaign.json")["engine_profile"]
                groups[profile].append(path)
            except (OSError, KeyError, ValueError):
                continue
        candidates = product(groups[LARGE], groups[SMALL])
    for first, second in candidates:
        try:
            a, b = [read_object(path / "manifest.json") for path in (first, second)]
            if any(
                a[key] != b[key]
                for key in (
                    "software_configuration",
                    "executions",
                    "schedulers",
                    "requirements",
                    "git",
                )
            ):
                continue
            if any(
                a["engine_definition"][key] != b["engine_definition"][key]
                for key in ("sensors", "actuators")
            ):
                continue
            _, sa, _, one = step_run(first)
            path, sb, run, two = step_run(second)
            if (
                sa["engine_profile"] == LARGE
                and sb["engine_profile"] == SMALL
                and all(
                    s["execution"] == "COMPLETED" and s["verdict"] in ("PASS", "FAIL")
                    for s in (sa, sb)
                )
            ):
                return path, sb, run, one, two
        except (OSError, KeyError, ValueError):
            if paths:
                raise
    raise ValueError(
        "No matching recordings. Choose Run both engines or return to slide 11."
    )


@dataclass(frozen=True)
class SpeedSample:
    """The two snapshot fields used by the fixed-target overshoot evaluator."""

    simulation_time_s: float
    validated_rotor_speed_rpm: float


def replay(record, shortened=False):
    """Run the project evaluator again on the saved samples. Never change the package."""
    fields = dict(record.definitions[CHECK])
    if (
        fields.pop("type") != "OvershootRequirementEvaluator"
        or fields["target_signal"] is not None
    ):
        raise ValueError("This demonstration requires a fixed-target overshoot check.")
    fields["signal"] = NumericSignal(fields["signal"])
    evaluator = OvershootRequirementEvaluator(**fields)
    action = dict(
        next(
            a
            for a in record.report["action_results"]
            if a["action_id"] == evaluator.reference_action_id
        )
    )
    action.pop("type", None)
    action["status"] = ActionExecutionStatus(action["status"])
    step = ActionResult(**action)
    if (
        step.status is not ActionExecutionStatus.EXECUTED
        or evaluator.evaluation_duration_s != 8
    ):
        raise ValueError("The demo needs an executed step with an eight-second window.")
    end = step.execution_time_s + (7.0 if shortened else 8.0)
    samples = tuple(
        SpeedSample(t, speed)
        for t, speed in zip(
            record.times, record.values(evaluator.signal.value), strict=True
        )
        if step.execution_time_s <= t <= end + 1e-10
    )
    context = EvaluationContext(
        snapshots=samples,
        events=(),
        action_results={step.action_id: step},
        time_step_s=record.period_s,
    )
    return evaluator.evaluate(context)


class Screen(QWidget):
    """Fit the 16:9 slides to the current monitor without cropping."""

    def __init__(self, viewer):
        super().__init__()
        self.viewer = viewer
        self.page = 1
        self.image_key = None
        self.area = QRectF()
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)

    def paintEvent(self, event):
        view = self.viewer
        w = min(self.width(), self.height() * 16 / 9)
        h = w * 9 / 16
        self.area = QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)
        pixels = max(960, min(3840, round(w * self.devicePixelRatioF())))
        if self.image_key != (self.page, pixels):
            self.image = view.pdf.render(self.page, pixels)
            self.image_key = (self.page, pixels)
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#070f18"))
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(self.area, self.image)
        p.end()

    def hit(self, point):
        if not self.area.contains(point):
            return None
        x = (point.x() - self.area.x()) * 960 / self.area.width()
        y = (point.y() - self.area.y()) * 540 / self.area.height()
        if self.page in CUES and y > 414:
            return -1
        if self.page == CLOSE_SLIDE and y > 435 and 35 < x < 925:
            return CLOSE_SLIDE + 1 + int((x - 35) // 222.5)
        if self.page > CLOSE_SLIDE and y > 483:
            return CLOSE_SLIDE
        return None

    def mouseMoveEvent(self, event):
        self.setCursor(
            Qt.PointingHandCursor if self.hit(event.position()) else Qt.ArrowCursor
        )

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            self.viewer.flip(self.page - 1)
            return
        target = self.hit(event.position())
        if target == -1:
            self.viewer.demo(self.page)
        elif target:
            self.viewer.flip(target)
        elif self.page < CLOSE_SLIDE:
            self.viewer.flip(self.page + 1)


class Interview(VerificationWorkbench):
    def __init__(self, directory, settings):
        super().__init__(
            WorkbenchModel(directory, CAMPAIGNS["engine-response"]), settings=settings
        )
        self.pdf = MacDeck(DECK)
        self.standard_keys = list(self.shortcuts)
        self.views = QStackedWidget()
        self.workbench = self.takeCentralWidget()
        self.screen = Screen(self)
        self.views.addWidget(self.screen)
        self.views.addWidget(self.workbench)
        self.setCentralWidget(self.views)
        self.setWindowTitle("Mini-FADEC   /   Presentation and engineering workbench")
        self.deck_keys = []
        self.demo_keys = []
        self.demo_number = None
        self.previous_page = 1
        self.back = QPushButton("Return to slides  ·  ⌘↩")
        self.back.setStyleSheet(
            "background:#8dedcf;color:#101916;font-weight:bold;padding:4px 12px;"
        )
        self.back.clicked.connect(self.resume_slides)
        self.pair_paths = None
        self.last_step = None
        self.step = None
        self.actions = {}
        for page, title, action in (
            (7, "Zoom to peak", self.zoom_peak),
            (8, "Test 7 s only", lambda: self.assess(True)),
            (8, "Recheck 8 s", self.assess),
            (8, "Open requirement", self.requirement),
            (10, "Run both engines", self.run_pair),
            (10, "Saved overlay", lambda: self.overlay()),
        ):
            button = QPushButton(title)
            button.clicked.connect(action)
            self.actions[title] = (page, button)
            self.statusBar().addPermanentWidget(button)
        self.statusBar().addPermanentWidget(self.back)
        for key in ("Right", "Space", "PgDown", "Return"):
            self.bind(key, self.forward)
        for key in ("Left", "PgUp", "Backspace"):
            self.bind(key, lambda: self.flip(self.screen.page - 1))
        self.bind("Home", lambda: self.flip(1))
        self.bind("End", lambda: self.flip(CLOSE_SLIDE))
        self.bind("F", self.fullscreen)
        self.bind("Esc", self.back_or_exit)
        self.bind("D", lambda: self.demo(self.screen.page))
        for i, cue in enumerate(CUES, 1):
            self.bind(str(i), lambda c=cue: self.demo(c))
        for key in ("Ctrl+Return", "Ctrl+Enter", "Esc"):
            self.bind(key, self.resume_slides, True)
        self.flip(1)

    def bind(self, key, fn, in_demo=False):
        sc = QShortcut(QKeySequence(key), self)
        sc.setAutoRepeat(False)
        sc.activated.connect(fn)
        (self.demo_keys if in_demo else self.deck_keys).append(sc)

    def back_or_exit(self):
        if self.screen.page > CLOSE_SLIDE:
            self.flip(CLOSE_SLIDE)
        elif self.isFullScreen():
            self.showNormal()

    def fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def mode(self, in_demo):
        self.views.setCurrentWidget(self.workbench if in_demo else self.screen)
        for key in self.deck_keys:
            key.setEnabled(not in_demo)
        for key in self.standard_keys + self.demo_keys:
            key.setEnabled(in_demo)
        self.statusBar().setVisible(in_demo)
        for cue, button in self.actions.values():
            button.setVisible(in_demo and self.demo_number == cue)
        if not in_demo:
            if self.isVisible():
                self.activateWindow()
            self.screen.setFocus()

    def forward(self):
        if self.screen.page != CLOSE_SLIDE:
            self.flip(self.screen.page + 1)

    def flip(self, page):
        self.screen.page = max(1, min(self.pdf.count, page))
        self.mode(False)
        self.screen.update()

    def resume_slides(self):
        f = self.live.frame
        if (
            f
            and f.playing
            and not f.recording
            and not f.progress
            and not self.live.pending
        ):
            self.live.play.click()
        self.console.hide()
        self.flip(self.previous_page + int(self.previous_page == self.demo_number))

    def demo(self, cue):
        if cue not in CUES:
            return
        self.previous_page = self.screen.page
        self.demo_number = cue
        self.mode(True)
        if self.locked():
            self.go("Test campaigns" if self.model.busy else "Signal analysis")
            return
        if cue == 4:
            self.requirement()
        elif cue == 5:
            self.go("Live simulation")
        elif cue == 6:
            self.campaigns.form(CAMPAIGNS["engine-response"])
            self.go("Test cases")
            self.cases.clear_selection()
            self.cases.name.clear()
            self.cases.tests.choose("test", CASE)
            self.cases.tests.query.setText(CASE)
        elif cue in (7, 8):
            self.go("Signal analysis")
            self.step = None
            self.analysis.available(False)
            current = (
                self.model.directory
                if (
                    self.model.summary
                    and self.model.summary["engine_profile"] == LARGE
                    and self.model.summary["campaign_id"] == CASE
                )
                else self.last_step
            )
            self.background(
                lambda: reference_step(self.model.root, current),
                lambda data: self.show_samples(data, cue),
                message="Checking the recorded step…",
            )
        elif cue == 10:
            self.campaigns.form(CAMPAIGNS["engine-response"])
            self.go("Test campaigns")

    def requirement(self):
        if self.locked():
            return
        self.go("Traceability")
        p = self.trace
        p.source.setCurrentIndex(0)
        p.requirements.choose("requirement", REQUIREMENT)
        p.requirements.query.setText(REQUIREMENT)
        p.links.choose("evaluator", CHECK)

    def plot(self, record, check):
        p = self.analysis
        self.go("Signal analysis")
        p.present(record, check)
        p.align.setCurrentIndex(p.align.findData("THROTTLE_CHANGED"))
        p.draw()
        p.panes.setSizes([365, 186])
        if self.workbench.isVisible():
            # Qt can clear window focus while disposing the previous plot.
            QTimer.singleShot(0, self.restore_focus)

    def restore_focus(self):
        if self.workbench.isVisible() and not self.stopping:
            self.activateWindow()
            self.back.setFocus()

    def show_samples(self, package, cue):
        path, summary, run, record = package
        self.last_step = path
        self.step = record
        self.model.accept_package(path, summary)
        self.model.run_index = summary["runs"].index(run)
        self.populate()
        p = self.analysis
        p.pinned = None
        p.pin.setText("Pin reference")
        p.pin.setToolTip("Keep this recording for comparison across packages")
        if cue == 7:
            # Show only unscored samples. The original recording is immutable.
            self.plot(replace(record, report={"overall_result": "SAMPLES"}), None)
            p.panes.widget(1).setCurrentIndex(1)
            p.run.setCurrentIndex(0)
            p.info.setText(
                f"{record.engine_label}   /   {SCENARIO}   /   {path.name}   /   Recorded samples"
            )
            p.charts.plots[0].setXRange(0, 8, padding=0.01)
            self.note("Read the validated speed in the first 8 seconds after the step.")
        else:
            p.run.setCurrentIndex(p.run.findData(self.model.run_index))
            p.panes.widget(1).setCurrentIndex(0)
            self.assess()

    def zoom_peak(self):
        if not self.step or self.locked():
            return
        self.plot(replace(self.step, report={"overall_result": "SAMPLES"}), None)
        p = self.analysis
        times, speeds = self.step.curve(
            "validated_rotor_speed_rpm", self.step.origin("THROTTLE_CHANGED")
        )
        valid = [
            (y, t)
            for t, y in zip(times, speeds, strict=True)
            if 0 <= t <= 8 and math.isfinite(y)
        ]
        if not valid:
            self.note("No valid speed samples.", True)
            return
        peak, time = max(valid, key=lambda pair: pair[0])
        graph = p.charts.plots[0]
        graph.setXRange(time - 0.18, time + 0.18, padding=0)
        graph.setYRange(peak - 190, peak + 60, padding=0)
        graph.plot(
            [time], [peak], symbol="o", symbolSize=10, symbolBrush="#ffd080", pen=None
        )
        p.info.setText(
            f"Highest validated sample    /    +{time:.3f} s    /    {peak:,.0f} rpm    /    8 s from throttle step"
        )
        self.note("Hover on the marked sample. Reset view restores the full run.")

    def assess(self, shortened=False):
        if not self.step or self.locked():
            return
        record = self.step
        result = replay(record, shortened)
        p = self.analysis
        if shortened:
            # Preview a shorter input without modifying the recorded verdict.
            end = record.origin("THROTTLE_CHANGED") + 7
            visible = record.times <= end + 1e-10
            prefix = replace(
                record,
                times=record.times[visible],
                signals={k: v[visible] for k, v in record.signals.items()},
                events=tuple(
                    e for e in record.events if float(e["simulation_time_s"]) <= end
                ),
                report={
                    "overall_result": "INCOMPLETE"
                    if result.status.value == "NOT_EVALUATED"
                    else result.status.value
                },
            )
            self.plot(prefix, None)
            p.run.setCurrentIndex(0)
            p.panes.widget(1).setCurrentIndex(1)
            p.info.setText(
                f"7 s preview   /   {result.status.value}   /   {result.message}   /   Saved evidence unchanged"
            )
            p.charts.plots[0].setXRange(0, 8, padding=0.01)
            self.note("Preview only. The rule still requires the full 8 s.")
        else:
            self.plot(record, CHECK)
            saved = record.checks(CHECK)[0]
            p.run.setCurrentIndex(p.run.findData(self.model.run_index))
            p.panes.widget(1).setCurrentIndex(0)
            p.criteria.choose("id", CHECK)
            p.criteria.query.setText(CHECK)
            p.info.setText(
                f"{REQUIREMENT}   /   Evaluated again   /   {result.status.value}   /   {result.message}   /   8 s"
            )
            if (
                result.status.value != saved["status"]
                or result.evidence.measured_value != saved["evidence"]["measured_value"]
            ):
                self.note(
                    "The replay and the saved check disagree. Review the package.", True
                )
            else:
                self.note(
                    "The replay matches the recorded check. Open the requirement to trace it."
                )

    def run_pair(self):
        if self.locked():
            return
        self.go("Test campaigns")
        self.campaigns.form(CAMPAIGNS["engine-response"])
        self.start_campaign()
        if self.model.busy:
            self.pair_paths = []
            self.note("Running the reference P1000 campaign, then the P550 comparison.")

    def poll(self):
        # Use the normal campaign worker, progress display and cancellation.
        was_running = self.model.busy
        super().poll()
        if not was_running or self.model.busy or self.stopping:
            return
        m = self.model
        if self.pair_paths is None:
            if (
                m.summary
                and m.summary["campaign_id"] == CASE
                and m.summary["engine_profile"] == LARGE
            ):
                self.last_step = m.directory
            return
        if (
            not m.directory
            or m.summary["execution"] != "COMPLETED"
            or m.status not in ("PASS", "FAIL")
        ):
            self.pair_paths = None
            self.note(
                "Comparison stopped. Review the campaign or use the saved overlay."
            )
            return
        self.pair_paths.append(m.directory)
        if len(self.pair_paths) == 1:
            self.campaigns.form(
                replace(CAMPAIGNS["engine-response"], engine_profile=SMALL)
            )
            self.start_campaign()
            if not m.busy:
                self.pair_paths = None
            return
        paths, self.pair_paths = tuple(self.pair_paths), None
        self.overlay(paths)

    def overlay(self, paths=None):
        if self.locked():
            return
        self.background(
            lambda: recorded_pair(self.model.root, paths),
            self.compare,
            message="Checking controller, timing, interfaces and recordings…",
        )

    def compare(self, package):
        path, summary, run, first, second = package
        self.model.accept_package(path, summary)
        self.model.run_index = summary["runs"].index(run)
        self.populate()
        p = self.analysis
        p.pinned = first
        p.pin.setText("Unpin reference")
        p.pin.setToolTip(str(first.directory))
        p.run.setCurrentIndex(p.run.findData(self.model.run_index))
        p.panes.widget(1).setCurrentIndex(0)
        self.plot(second, CHECK)
        p.criteria.query.setText(CHECK)
        self.note("Two recorded 70% steps aligned at the throttle change.")


def main():
    app = QApplication(["Mini-FADEC"])
    with TemporaryDirectory() as tmp:
        settings = QSettings(str(Path(tmp) / "demo.ini"), QSettings.IniFormat)
        window = Interview(data_root() / "campaigns", settings)
        window.showMaximized()
        try:
            return app.exec()
        finally:
            window.pdf.close()


if __name__ == "__main__":
    raise SystemExit(main())
