"""Unified native desktop shell. Workers never receive a widget reference."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import partial
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDockWidget,
    QFileDialog,
    QFormLayout,
    QFrame,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QSpinBox,
    QStackedWidget,
    QWidget,
)

from simulation.application.dashboard_model import DashboardSimulation
from simulation.application.workbench_model import WorkbenchModel
from simulation.campaigns.evidence import inspect_package
from simulation.paths import data_root
from simulation.ui.analysis import SignalPage, review_status
from simulation.ui.design import T
from simulation.ui.live import LivePage
from simulation.ui.planning import Campaigns
from simulation.ui.review import Cases, Configuration, Overview, Reports, Trace
from simulation.ui.theme import apply_theme, icon
from simulation.ui.widgets import Page, button, label, layout, panel, row, state

NAVIGATION = (
    ("Overview", "view-dashboard-outline", "WORKSPACE"),
    ("Live simulation", "pulse", ""),
    ("Test cases", "clipboard-list-outline", "VERIFICATION"),
    ("Test campaigns", "playlist-play", ""),
    ("Traceability", "source-branch", ""),
    ("Signal analysis", "chart-line", "REVIEW"),
    ("Model and config", "cube-outline", ""),
    ("Evidence", "file-document-outline", ""),
    ("Settings", "cog-outline", ""),
)


class Preferences(Page):
    def __init__(self, shell):
        super().__init__("Application settings")
        self.shell = shell
        cfg = shell.settings
        card, box = panel("Display and interaction")
        fields = QFormLayout()
        self.interval = QSpinBox()
        self.interval.setRange(50, 1000)
        self.interval.setSingleStep(50)
        self.interval.setSuffix(" ms")
        self.interval.setValue(cfg.value("refresh", 100, int))
        self.history = QSpinBox()
        self.history.setRange(5, 60)
        self.history.setSuffix(" s")
        self.history.setValue(cfg.value("history", 60, int))
        self.remember = QCheckBox("Restore panel sizes on startup")
        self.remember.setChecked(cfg.value("remember", True, bool))
        for title, field in [
            ("Live display refresh", self.interval),
            ("Live plot window", self.history),
            ("Layout", self.remember),
        ]:
            fields.addRow(title, field)
        box.addLayout(fields)
        box.addWidget(
            label(
                "Display refresh and the visible time window affect presentation only. The scheduler owns all simulation timing.",
                "secondary",
                True,
            )
        )
        self.body.addWidget(card)
        storage, box = panel("Evidence root")
        self.path = label(str(shell.model.root.resolve()), "mono", True)
        box.addLayout(
            row(
                (self.path, 1),
                button("Choose directory", self.choose, "folder-outline"),
            )
        )
        box.addWidget(
            label(
                "Campaign packages and exported comparison plots use this directory. The --root option overrides your saved path. "
                f"Manual recordings and individual scenarios use {data_root() / 'runs'}.",
                "secondary",
                True,
            )
        )
        self.body.addWidget(storage)
        keys, box = panel("Keyboard shortcuts")
        for sequence, desc in [
            ("Ctrl+1 … Ctrl+9", "Switch workspace"),
            ("Ctrl+O", "Open a campaign package"),
            ("Ctrl+F", "Focus table search"),
            ("Ctrl+J", "Show or hide the diagnostic console"),
            ("Ctrl+C", "Copy selected value"),
        ]:
            chord = " – ".join(
                QKeySequence(part).toString(QKeySequence.NativeText)
                for part in sequence.split(" … ")
            )
            box.addLayout(row((label(chord, "mono"), 1), (label(desc, "secondary"), 3)))
        self.body.addWidget(keys)
        self.body.addStretch()
        self.interval.valueChanged.connect(self.apply)
        self.history.valueChanged.connect(self.apply)
        self.remember.toggled.connect(self.apply)
        self.apply()

    def apply(self, *_):
        s = self.shell
        s.live.window_s = self.history.value()
        s.live.timer.setInterval(self.interval.value())
        for key, val in (
            ("refresh", self.interval.value()),
            ("history", self.history.value()),
            ("remember", self.remember.isChecked()),
        ):
            s.settings.setValue(key, val)

    def choose(self):
        s = self.shell
        if s.locked():
            return
        path = QFileDialog.getExistingDirectory(
            self, "Select campaign directory", self.path.text()
        )
        if path:
            s.settings.setValue("root", path)
            s.model.root = Path(path)
            s.model.configure(s.model.campaign)
            self.path.setText(path)
            s.populate()


class VerificationWorkbench(QMainWindow):
    def __init__(self, model=None, *, simulation=None, settings=None):
        super().__init__()
        apply_theme(QApplication.instance())
        self.settings = settings or QSettings("Mini-FADEC", "Workbench")
        self.model = model or WorkbenchModel(
            Path(self.settings.value("root", str(data_root() / "campaigns")))
        )
        self.executed = None
        self.io = ThreadPoolExecutor(max_workers=1, thread_name_prefix="recording")
        self.loading = None
        self.stopping = False
        self.closing = False
        self.last_event = None
        self.last_model = None
        self.setWindowTitle("Mini-FADEC   /   Engineering workbench")
        self.setWindowIcon(icon("fan", T.accent))
        self.resize(1366, 800)
        self.setMinimumSize(1080, 660)
        host = QWidget()
        self.setCentralWidget(host)
        root = layout(host, gap=0)
        header = QFrame()
        header.setObjectName("bar")
        bar = layout(header, horizontal=True, margin=T.inset, gap=T.inset)
        logo = label()
        logo.setPixmap(icon("fan", T.accent).pixmap(24, 24))
        self.context = label("", "mono")
        self.result = label("NOT RUN", "heading")
        for w in (
            logo,
            label("MINI-FADEC", "brand"),
            label(" /  ENGINEERING WORKBENCH", "caption"),
        ):
            bar.addWidget(w)
        bar.addSpacing(T.gutter)
        bar.addWidget(self.context, 1)
        bar.addWidget(self.result)
        self.open_button = button("Open package", self.browse, "folder-open-outline")
        self.console_button = button("Console", self.toggle_console, "console")
        self.console_button.setCheckable(True)
        bar.addWidget(self.open_button)
        bar.addWidget(self.console_button)
        root.addWidget(header)
        middle = layout(horizontal=True, gap=0)
        root.addLayout(middle, 1)
        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(T.sidebar)
        nav = layout(rail, margin=T.inset, gap=T.unit)
        middle.addWidget(rail)
        self.stack = QStackedWidget()
        middle.addWidget(self.stack, 1)
        self.buttons = {}
        self.pages = {}
        self.shortcuts = []
        self.overview = Overview(self)
        self.cases = Cases(self)
        self.campaigns = Campaigns(self)
        self.trace = Trace(self)
        self.analysis = SignalPage(self)
        self.config = Configuration(self)
        self.reports = Reports(self)
        self.live = LivePage(simulation or DashboardSimulation())
        self.preferences = Preferences(self)
        views = (
            self.overview,
            self.live,
            self.cases,
            self.campaigns,
            self.trace,
            self.analysis,
            self.config,
            self.reports,
            self.preferences,
        )
        for i, ((name, glyph, group), page) in enumerate(
            zip(NAVIGATION, views, strict=True), 1
        ):
            if group:
                nav.addSpacing(T.inset)
                nav.addWidget(label("   " + group, "caption"))
                nav.addSpacing(T.unit)
            if name == "Settings":
                nav.addStretch()
                nav.addWidget(label("   LOCAL   /   SIL", "caption"))
            cb = partial(self.go, name)
            action = button(
                "Requirements" if name == "Traceability" else name,
                cb,
                glyph,
                "nav",
                f"{name}   ·   " + self.shortcut(f"Ctrl+{i}", cb),
            )
            action.setCheckable(True)
            nav.addWidget(action)
            self.buttons[name] = action
            self.pages[name] = page
            self.stack.addWidget(page)
        self.shortcut("Ctrl+O", self.browse)
        self.shortcut("Ctrl+F", self.find)
        self.shortcut("Ctrl+J", self.toggle_console)
        self.console = QDockWidget("Events and diagnostics", self)
        self.console.setAllowedAreas(Qt.BottomDockWidgetArea | Qt.TopDockWidgetArea)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(1000)
        self.console.setWidget(self.log)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.console)
        self.console.visibilityChanged.connect(self.console_button.setChecked)
        self.console.hide()
        self.statusBar().setSizeGripEnabled(False)
        self.live_status = label("Live   /   OFF", "readout")
        self.live_status.setMinimumWidth(2 * T.sidebar)
        self.live_status.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.statusBar().addPermanentWidget(self.live_status)
        self.statusBar().showMessage("Local simulation   ·   No hardware connected")
        self.live.logged.connect(self.note)
        self.live.updated.connect(self.on_frame)
        self.live.recordingReady.connect(self.review_recording)
        self.tick = QTimer(self)
        self.tick.timeout.connect(self.poll)
        self.tick.start(80)
        self.populate()
        self.go("Overview")
        self.restore()

    def shortcut(self, seq, callback):
        key = QKeySequence(seq)
        sc = QShortcut(key, self)
        sc.activated.connect(callback)
        self.shortcuts.append(sc)
        return key.toString(QKeySequence.NativeText)

    def find(self):
        from simulation.ui.widgets import Table

        for table in self.stack.currentWidget().findChildren(Table):
            if table.query.isVisible():
                table.query.setFocus()
                table.query.selectAll()
                return

    def go(self, name):
        page = self.pages[name]
        self.stack.setCurrentWidget(page)
        for key, b in self.buttons.items():
            b.setChecked(key == name)
        if page is self.overview:
            self.overview.history()
        elif page is self.live and self.live.frame:
            self.live.render_plots(self.live.frame)
        self.update_header()

    def update_header(self):
        m = self.model
        if self.stack.currentWidget() == self.live:
            f = self.live.frame
            self.context.setText(
                "LIVE    /    "
                + (
                    f.profile_info.get("display_name") or f.snapshot.plant_display_name
                    if f
                    else "Preparing simulation"
                )
            )
            if f and f.restart_required:
                state(self.result, "ERROR")
            elif f and f.result:
                state(self.result, f.result.overall_status.value)
            elif f and f.progress:
                state(self.result, "RUNNING" if f.playing else "PAUSED")
            else:
                state(
                    self.result,
                    "MANUAL" if self.live.mode.currentData() == "manual" else "NOT_RUN",
                )
        elif self.stack.currentWidget() == self.trace and self.trace.historical:
            self.context.setText("HISTORICAL    /    Engine model")
            state(self.result, "REFERENCE ONLY")
        elif self.stack.currentWidget() == self.analysis and not m.busy:
            record = self.analysis.records[-1] if self.analysis.records else None
            if len(self.analysis.records) == 2:
                self.context.setText("COMPARISON    /    Recorded outcomes")
                state(
                    self.result,
                    "    ·    ".join(
                        f"R{i}  {review_status(r)}"
                        for i, r in enumerate(self.analysis.records, 1)
                    ),
                )
            else:
                self.context.setText(
                    "RECORDING    /    "
                    + (record.directory.name if record else "No recording selected")
                )
                state(self.result, review_status(record) if record else "NOT_RUN")
        elif m.busy or (
            self.stack.currentWidget() == self.campaigns
            and self.executed is not None
            and m.directory == self.executed
        ):
            self.context.setText("CAMPAIGN    /    " + m.campaign.campaign_id)
            state(self.result, m.status)
        elif self.stack.currentWidget() == self.campaigns or not m.directory:
            self.context.setText(
                f"PLAN    /    {m.campaign.campaign_id}    ·    {m.plan.profile.display_name}"
            )
            state(self.result, "NOT_RUN")
        else:
            self.context.setText("EVIDENCE    /    " + m.directory.name)
            state(self.result, m.status)
        self.context.setToolTip(self.context.text())

    def on_frame(self, f):
        self.live_status.setText(
            f"Sim {'active' if f.playing else 'paused'}   /   Engine {f.snapshot.operating_state.value}   ·   {f.snapshot.simulation_time_s:.3f} s   "
        )
        if self.stack.currentWidget() == self.live:
            self.update_header()
        if self.last_model is not f.model:
            self.last_event = None
            self.last_model = f.model
        if f.events:
            last = f.events[-1]
            if self.last_event != last:
                for e in f.events:
                    if (
                        self.last_event is None
                        or e.event_sequence > self.last_event.event_sequence
                        or last.event_sequence < self.last_event.event_sequence
                    ):
                        self.log.appendPlainText(
                            f"{e.simulation_time_s:9.3f} s    {e.severity.value:<9}    {e.event_type.value}    {e.message}"
                        )
                self.last_event = last

    def toggle_console(self):
        show = not self.console.isVisible()
        self.console.setVisible(show)
        if show:
            self.resizeDocks([self.console], [T.control * 4], Qt.Vertical)

    def note(self, message, error=False):
        self.log.appendPlainText(
            f"{datetime.now():%H:%M:%S}       {'ERROR' if error else 'INFO'}         {message}"
        )
        self.statusBar().showMessage(message, 12000)
        if error and not self.console.isVisible():
            self.toggle_console()

    def populate(self):
        for page in [
            self.overview,
            self.cases,
            self.trace,
            self.config,
            self.reports,
            self.campaigns,
        ]:
            page.update_data()
        self.analysis.update_runs()
        self.update_header()

    def locked(self):
        if self.model.busy or self.loading or self.stopping:
            self.note("Wait for the current operation to finish.")
            return True
        return False

    def background(self, job, callback, on_error=None, message="Reading evidence…"):
        if self.locked():
            return
        self.loading = (self.io.submit(job), callback, on_error)
        self.analysis.setEnabled(False)
        self.campaigns.setEnabled(False)
        self.cases.setEnabled(False)
        self.reports.setEnabled(False)
        self.trace.setEnabled(False)
        self.open_button.setEnabled(False)
        self.statusBar().showMessage(message)

    def browse(self):
        if self.locked():
            return
        path = QFileDialog.getExistingDirectory(
            self, "Open campaign package", str(self.model.root)
        )
        if path:
            self.load(Path(path))

    def browse_relative(self, step):
        packages = self.model.packages()
        if packages:
            current = self.model.directory
            index = packages.index(current) + step if current in packages else 0
            self.load(packages[index % len(packages)])
        else:
            self.note("No finalized evidence under " + str(self.model.root))

    def load(self, path):
        def done(summary):
            self.model.accept_package(path, summary)
            self.populate()
            self.go("Evidence")
            self.note(f"Verified package   /   {path.name}")

        self.background(lambda: inspect_package(path), done)

    def review_recording(self, path):
        if not self.locked():
            self.go("Signal analysis")
            self.analysis.run.setCurrentIndex(0)
            self.analysis.load(path)

    def open_file(self, path):
        if not path.is_file() or not QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(path.resolve()))
        ):
            self.note(f"Unable to open {path}", True)

    def start_campaign(self):
        if self.locked() or not self.campaigns.valid:
            return
        f = self.live.frame
        if (
            self.live.pending
            or f
            and (f.playing or f.recording or f.progress and not f.result)
        ):
            self.note(
                "Pause manual simulation and stop recording, or finish the live scenario first.",
                True,
            )
            return
        try:
            self.executed = None
            self.model.start()
            self.live.setEnabled(False)
            self.open_button.setEnabled(False)
            self.analysis.setEnabled(False)
            self.populate()
            self.note("Started campaign   /   " + self.model.campaign.campaign_id)
        except (ValueError, RuntimeError, OSError) as exc:
            self.note(str(exc), True)

    def cancel(self):
        if (
            self.model.busy
            and QMessageBox.question(
                self,
                "Cancel campaign?",
                "Stop after the current step and finalize partial evidence?",
            )
            == QMessageBox.Yes
        ):
            self.model.cancel()
            self.campaigns.update_data()
            self.update_header()

    def poll(self):
        if self.loading and self.loading[0].done():
            future, callback, on_error = self.loading
            self.loading = None
            self.analysis.setEnabled(True)
            self.campaigns.setEnabled(True)
            self.cases.setEnabled(True)
            self.reports.setEnabled(True)
            self.trace.setEnabled(True)
            self.open_button.setEnabled(True)
            self.statusBar().showMessage("Ready")
            if not self.stopping:
                try:
                    callback(future.result())
                except Exception as exc:
                    if on_error:
                        on_error(str(exc))
                    else:
                        self.note(str(exc), True)
        if self.model.busy:
            try:
                changed = self.model.poll()
                if not self.model.busy:
                    self.executed = self.model.directory
                    self.populate()
                    self.note(
                        "Campaign " + self.model.status + "   /   " + str(self.executed)
                    )
                elif changed:
                    self.campaigns.update_data()
            except Exception as exc:
                self.note(str(exc), True)
                self.campaigns.update_data()
            finally:
                if not self.model.busy:
                    self.live.setEnabled(True)
                    self.open_button.setEnabled(True)
                    self.analysis.setEnabled(True)
                    self.update_header()
        if (
            self.stopping
            and not self.model.busy
            and not self.loading
            and not self.live.session.isRunning()
        ):
            self.close()

    def splitters(self):
        from PySide6.QtWidgets import QSplitter

        for name, page in self.pages.items():
            for i, splitter in enumerate(page.findChildren(QSplitter)):
                yield f"panel/{name}/{i}", splitter

    def restore(self):
        if self.preferences.remember.isChecked():
            for name, pane in self.splitters():
                if self.settings.contains(name):
                    pane.restoreState(self.settings.value(name))

    def before_shutdown(self):
        """Hook for the legacy live launcher to save its final view."""

    def closeEvent(self, event):
        if self.closing:
            event.accept()
            return
        if not self.stopping:
            f = self.live.frame
            active = (
                self.model.busy
                or "scenario" in self.live.pending
                or bool(f and f.progress and not f.result)
            )
            if (
                active
                and QMessageBox.question(
                    self,
                    "Close workbench?",
                    "Cancel execution and finalize partial evidence before closing?",
                )
                != QMessageBox.Yes
            ):
                event.ignore()
                return
            self.before_shutdown()
            self.stopping = True
            self.setEnabled(False)
            self.statusBar().showMessage("Finalizing recordings…")
            self.model.cancel()
            self.live.timer.stop()
            self.live.session.requestInterruption()
            self.live.session.wait(120)
        if self.model.busy or self.loading or self.live.session.isRunning():
            event.ignore()
            return
        self.closing = True
        self.tick.stop()
        self.model.close()
        self.io.shutdown(wait=False)
        if self.preferences.remember.isChecked():
            for name, pane in self.splitters():
                self.settings.setValue(name, pane.saveState())
        else:
            self.settings.remove("panel")
        self.settings.sync()
        event.accept()

    def run(self):
        self.show()
        return QApplication.instance().exec()
