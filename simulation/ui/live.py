"""Native operator workspace bound to the existing dashboard service."""

import json
from dataclasses import asdict
from enum import Enum
from math import isfinite
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QGridLayout,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QSlider,
    QTabWidget,
    QWidget,
)

from simulation.application.dashboard_model import (
    DashboardFaultType,
    DashboardSensorFaultControls,
    DashboardSimulation,
)
from simulation.sensors.fault_injection import SensorChannel
from simulation.ui.charts import Charts, pen
from simulation.ui.design import T
from simulation.ui.session import Frame, LiveSession
from simulation.ui.widgets import (
    Page,
    Table,
    button,
    combo,
    label,
    layout,
    panel,
    prop,
    row,
    scroll,
    select,
    split,
    state,
)

CHANNELS = (
    (
        "Speed",
        "rpm",
        (
            ("rotor_speeds_rpm", "Truth", "truth"),
            ("measured_rotor_speeds_rpm", "Measured", "measured"),
            ("validated_rotor_speeds_rpm", "Validated", "validated"),
            ("speed_setpoints_rpm", "Target", "target"),
        ),
    ),
    (
        "EGT",
        "°C",
        (
            ("exhaust_temperatures_c", "Truth", "truth"),
            ("measured_exhaust_temperatures_c", "Measured", "measured"),
            ("validated_exhaust_temperatures_c", "Validated", "validated"),
        ),
    ),
    (
        "Fuel",
        "norm.",
        (
            ("requested_fuel_commands", "Requested", "requested"),
            ("allowed_fuel_commands", "Applied", "applied"),
        ),
    ),
    ("Thrust", "N", (("estimated_thrusts_n", "Estimated", "truth"),)),
)


def number(value, precision=0):
    if value is None:
        return "—"
    if abs(value) >= 1e7:
        return f"{value:.2e}"
    return f"{value:,.{precision}f}"


class LivePage(Page):
    updated = Signal(object)
    logged = Signal(str, bool)
    recordingReady = Signal(object)

    def __init__(self, sim: DashboardSimulation):
        super().__init__("Live simulation")
        self.frame: Frame | None = None
        self.pending = set()
        self.window_s = 60
        self.session = LiveSession(sim)
        self.session.acknowledged.connect(self.ack)
        self.session.failure.connect(self.failure)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.setInterval(100)
        self.timer.start()
        self.play = button("Resume", self.toggle, "play-pause")
        self.restart = button(
            "Restart sim",
            self.confirm_restart,
            "restart",
            hint="Reset the entire simulation to 0 s, paused with the engine OFF.",
        )
        self.status = label("STARTING", "heading")
        self.time = label("0.000 s", "readout")
        self.charts = Charts()
        self.setup_button = button(
            "Engine setup",
            lambda: self.tabs.setCurrentIndex(2),
            "cog-outline",
            hint="Swap JetCat engines and set scheduler timing while OFF",
        )
        self.faults_button = button(
            "Sensor faults",
            lambda: self.tabs.setCurrentIndex(1),
            "alert-outline",
            hint="Inject or clear rotor speed and EGT faults in manual mode",
        )
        self.plot_actions = (
            button("Fit plots", self.charts.reset, "fit-to-screen-outline"),
            button(
                "Export",
                lambda: self.charts.export(self.logged.emit),
                "tray-arrow-down",
            ),
        )
        for action in self.plot_actions:
            action.setAccessibleName(action.text())
        for w in [
            self.setup_button,
            self.faults_button,
            self.status,
            self.time,
            self.play,
            self.restart,
            *self.plot_actions,
        ]:
            self.top.addWidget(w)
        self.values = []
        strip, box = panel()
        strip_row = row()
        for title in (
            "ENGINE",
            "SENSORS",
            "LIMITER",
            "ROTOR  /  rpm",
            "EGT  /  °C",
            "FUEL  /  norm.",
            "THRUST  /  N",
        ):
            group = layout(gap=T.unit)
            group.addWidget(label(title, "caption"))
            value = label("—", "readout" if len(self.values) > 2 else "heading")
            group.addWidget(value)
            strip_row.addLayout(group, 1)
            self.values.append(value)
        box.addLayout(strip_row)
        self.body.addWidget(strip)
        for i, (title, units, traces) in enumerate(CHANNELS):
            p = self.charts.add(title, units, i == len(CHANNELS) - 1)
            for key, descr, role in traces:
                self.charts.trace(p, key, descr, role)
            if i == 1:
                self.intervene = p.plot(name="Intervention", pen=pen("target"))
                self.limit = p.plot(name="Limit", pen=pen("threshold"))
            self.charts.fit_legend(p)
        controls = QWidget()
        controls.setMinimumWidth(T.control * 10)
        side = layout(controls)
        self.info = label("Reading engine configuration…", "secondary", True)
        side.addWidget(self.info)
        self.mode = combo(
            "Simulation mode",
            [("Manual control", "manual"), ("Scenario runner", "scenario")],
        )
        self.mode.currentIndexChanged.connect(self.change_mode)
        self.engine, actions = panel()
        self.engine_buttons = []
        for title, command, kind in [
            ("Start", "start", "primary"),
            ("Shutdown", "shutdown", ""),
            ("Fault", "fault", "danger"),
            ("Reset FADEC", "reset", ""),
        ]:
            b = button(title, lambda k=command: self.send(k), kind=kind)
            if command == "fault":
                b.setToolTip(
                    "Request an engine fault. Use Sensor faults for RPM or EGT failures."
                )
            elif command == "reset":
                b.setToolTip(
                    "Request a fault reset in this run. The simulation clock continues."
                )
            self.engine_buttons.append(b)
        actions.addLayout(row(*self.engine_buttons))
        self.throttle = QSlider(Qt.Horizontal)
        self.throttle.setAccessibleName("Throttle percent")
        self.throttle.setRange(0, 100)
        self.throttle.setToolTip("Throttle demand, 0 to 100 percent")
        self.demand = label("0 %", "heading")
        self.throttle.valueChanged.connect(self.adjust)
        self.step = button(
            "Step",
            lambda: self.send("step"),
            hint="Advance one simulation step while paused",
        )
        actions.addLayout(
            row(label("Throttle"), (self.throttle, 1), self.demand, self.step)
        )
        side.addWidget(self.mode)
        side.addWidget(self.engine)
        self.runner, rbox = panel("Scenario")
        self.scenario = combo(
            "Select scenario",
            [
                (f"{s.scenario_id}  ·  {s.name.replace('_', ' ')}", i)
                for i, s in enumerate(sim.scenarios)
            ],
        )
        self.scenario.view().setMinimumWidth(
            max(
                self.scenario.fontMetrics().horizontalAdvance(self.scenario.itemText(i))
                for i in range(self.scenario.count())
            )
            + T.control * 2
        )
        rbox.addWidget(self.scenario)
        self.run_button = button(
            "Run scenario",
            lambda: self.send("scenario", self.scenario.currentData()),
            "play",
            "primary",
        )
        self.cancel = button("Cancel", self.cancel_scenario, "stop", "danger")
        self.scenario_detail = label("Select a procedure", "mono", True)
        rbox.addLayout(row(self.run_button, self.cancel))
        rbox.addWidget(self.scenario_detail)
        self.runner.hide()
        side.addWidget(self.runner)
        self.tabs = QTabWidget()
        self.telemetry, self.sensor_labels = self.sensor_grid()
        self.tabs.addTab(scroll(self.telemetry), "Monitor")
        self.tabs.addTab(scroll(self.fault_controls()), "Faults")
        self.tabs.addTab(scroll(self.config_controls(sim)), "Setup")
        self.timing = QWidget()
        timing = layout(self.timing)
        self.timing_info = label("", "mono", True)
        timing.addWidget(self.timing_info)
        self.tasks = Table(
            [
                ("task_name", "Task", 128),
                ("period_ticks", "Ticks", 72),
                ("execution_count", "Executed", 88),
                ("missed_release_count", "Missed", 80),
                ("next_release_tick", "Next tick", 104),
                ("last_release_tick", "Last release", 112),
                ("last_execution_tick", "Last execution", 128),
                ("effective_period_s", "Period [s]", 108),
                ("phase_offset_ticks", "Phase", 84),
                ("priority", "Priority", 92),
                ("release_count", "Releases", 100),
                ("skipped_execution_count", "Skipped", 96),
                ("enabled", "Enabled", 96),
                ("last_execution_simulation_time_s", "Last [s]", 114),
                ("next_release_simulation_time_s", "Next [s]", 114),
            ],
            mono=("task_name",),
            search="Find scheduler tasks",
        )
        timing.addWidget(self.tasks, 1)
        self.tabs.addTab(self.timing, "Timing")
        self.details = Table(
            [("field", "Snapshot field", 215), ("value", "Value", 125)],
            mono=("field", "value"),
            search="Find a diagnostic or signal",
        )
        self.tabs.addTab(self.details, "Details")
        self.tabs.currentChanged.connect(self.diagnostics)
        side.addWidget(self.tabs, 1)
        self.record_panel, record = panel()
        self.counts = label("", "mono", True)
        self.counts.hide()
        record.addWidget(self.counts)
        self.run_name = QLineEdit("dashboard_run")
        self.run_name.setAccessibleName("Recording name")
        self.run_name.setPlaceholderText("Recording name")
        self.record = button("Record", self.record_click, "record-circle-outline")
        self.inspect = button("Inspect", self.inspect_run, "chart-line")
        record.addLayout(row((self.run_name, 1), self.record, self.inspect))
        self.marker = QLineEdit()
        self.marker.setPlaceholderText("Event description")
        self.marker.setAccessibleName("Recording marker")
        self.add_marker = button("Add marker", self.mark)
        self.marker.returnPressed.connect(self.mark)
        record.addLayout(row((self.marker, 1), self.add_marker))
        side.addWidget(self.record_panel)
        self.notice = label("", "secondary", True)
        self.notice.hide()
        side.addWidget(self.notice)
        chart_area = scroll(self.charts)
        chart_area.setMinimumWidth(T.sidebar * 2)
        self.panes = split([controls, chart_area], [360, 780])
        self.panes.setStretchFactor(0, 0)
        self.panes.setStretchFactor(1, 1)
        self.body.addWidget(self.panes, 1)
        self.controls()
        self.session.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = event.size().width() < 1024
        self.setup_button.setText("Setup" if compact else "Engine setup")
        self.faults_button.setText("Faults" if compact else "Sensor faults")
        for action in self.plot_actions:
            action.setText("" if compact else action.accessibleName())

    def cancel_scenario(self):
        if (
            QMessageBox.question(
                self,
                "Cancel scenario?",
                "Stop this scenario and retain partial evidence?",
            )
            == QMessageBox.Yes
        ):
            self.send("cancel")

    def diagnostics(self, *_):
        if not self.frame:
            return
        tab = self.tabs.currentWidget()
        if tab == self.timing:
            d = self.frame.timing
            self.timing_info.setText(
                f"{d.preset_name}   ·   {d.base_tick_s * 1000:g} ms tick\nTick {d.current_tick}   ·   {d.total_missed_release_count} missed releases"
            )
            self.timing_info.setToolTip(
                "Last execution order   /   " + ", ".join(d.last_tick_execution_order)
            )
            self.tasks.update_values([vars(task) for task in d.tasks])
        elif tab == self.details:
            snapshot = asdict(self.frame.snapshot)
            plant = snapshot.pop("plant_diagnostics")
            values = {
                **(plant or {}),
                "numerical_guards": snapshot.pop("numerical_guards"),
                "saturations": snapshot.pop("saturations"),
                **snapshot,
            }
            self.details.update_values(
                [
                    {"field": key, "value": v.value if isinstance(v, Enum) else v}
                    for key, v in values.items()
                ]
            )

    def sensor_grid(self):
        w, box = panel()
        grid = QGridLayout()
        grid.setHorizontalSpacing(T.inset)
        grid.setVerticalSpacing(T.inset)
        values = {}
        for i, head in enumerate(("SOURCE", "SPEED  /  rpm", "EGT  /  °C")):
            grid.addWidget(label(head, "caption"), 0, i)
        for i, name in enumerate(
            ("Truth", "Measured", "Validated", "Health", "Period"), 1
        ):
            grid.addWidget(label(name), i, 0)
            for j in (1, 2):
                value = label("—", "mono")
                value.setAlignment(Qt.AlignRight)
                values[name, j] = value
                grid.addWidget(value, i, j)
                grid.setColumnStretch(j, 1)
        box.addLayout(grid)
        self.protection = label("", "mono", True)
        box.addWidget(self.protection)
        box.addStretch()
        return w, values

    def fault_controls(self):
        w, box = panel("Sensor fault injection")
        self.channel = combo(
            "Target sensor",
            [
                ("Rotor speed", SensorChannel.ROTOR_SPEED),
                ("EGT", SensorChannel.EXHAUST_TEMPERATURE),
            ],
        )
        self.fault_kind = combo(
            "Fault type", [(x.value, x) for x in DashboardFaultType]
        )
        box.addLayout(row((self.channel, 1), (self.fault_kind, 1)))
        self.hint = label("", "secondary", True)
        box.addWidget(self.hint)
        self.value = QLineEdit()
        self.value.setAccessibleName("Fault value")
        self.value.textEdited.connect(lambda: prop(self.value, "invalid", False))
        box.addWidget(self.value)
        self.channel.currentIndexChanged.connect(self.suggest)
        self.fault_kind.currentIndexChanged.connect(self.suggest)
        self.suggest()
        self.inject = button(
            "Inject / replace", lambda: self.fault("inject"), kind="danger"
        )
        self.clear = button("Clear channel", lambda: self.fault("clear"))
        self.clear_all = button(
            "Clear both",
            lambda: self.fault("clear_all"),
            hint="Clear both sensor faults",
        )
        box.addLayout(row(self.inject, self.clear, self.clear_all))
        self.current_fault = label("", "mono", True)
        self.current_fault.setAccessibleName("Configured sensor faults")
        box.addWidget(self.current_fault)
        self.fuel_status = label("", "secondary")
        self.fuel_fault = button(
            "Simulate fuel loss",
            lambda: self.send("fuel", not self.frame.fuel_loss),
            kind="danger",
            hint="Toggle physical fuel delivery loss in the simulated plant",
        )
        box.addLayout(row((self.fuel_status, 1), self.fuel_fault))
        box.addStretch()
        return w

    def config_controls(self, sim):
        w, box = panel()
        self.profile = combo(
            "Engine profile",
            [
                (x.selection_label, x.profile_id)
                for x in sim.available_engine_profiles()
            ],
        )
        self.plant = combo(
            "Plant model",
            [(x.display_name, x.model.value) for x in sim.available_plant_models()],
        )
        self.scheduler = combo("Scheduler preset", sim.available_scheduler_presets())
        form = QFormLayout()
        self.config = [self.profile, self.plant, self.scheduler]
        for field, title, name in zip(
            self.config,
            ("Engine profile", "Plant model", "Scheduler"),
            ("profile", "plant", "scheduler"),
        ):
            form.addRow(title, field)
            field.activated.connect(
                lambda _, f=field, n=name: self.send(n, f.currentData())
            )
        box.addLayout(form)
        self.setup_hint = label("", "secondary", True)
        box.addWidget(self.setup_hint)
        self.metadata = QPlainTextEdit()
        self.metadata.setReadOnly(True)
        self.metadata.setMinimumHeight(T.control * 6)
        box.addWidget(self.metadata)
        return w

    def confirm_restart(self):
        f = self.frame
        if not f:
            return
        if not f.restart_required:
            message = (
                "Restart the simulation at 0 s? This clears live plots, throttle and faults. "
                "The engine will be OFF and paused in manual control with the same settings and timing."
            )
            if f.recording:
                message += "\n\nThe current recording will be stopped and saved."
            elif f.progress and not f.result:
                message += "\n\nThe active scenario will be cancelled and its partial results saved."
            if (
                QMessageBox.question(
                    self,
                    "Restart simulation?",
                    message,
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                != QMessageBox.Yes
            ):
                return
        self.send("restart")

    def toggle(self):
        if self.frame:
            self.send("play", not self.frame.playing)

    def change_mode(self):
        runner = self.mode.currentData() == "scenario"
        self.send("runner" if runner else "manual", self.scenario.currentData())

    def send(self, name, *args):
        if name == "profile" and self.frame and self.frame.profile == args[0]:
            return
        if name != "throttle":
            if name in self.pending:
                return
            self.pending.add(name)
        self.session.send(name, *args)
        self.controls()

    def suggest(self):
        c = DashboardSensorFaultControls()
        c.select_channel(self.channel.currentData())
        c.select_fault_type(self.fault_kind.currentData())
        self.hint.setText(c.value_hint())
        self.value.setText(c.value_text)
        self.value.setEnabled(c.selected_fault_type != DashboardFaultType.DROPOUT)
        prop(self.value, "invalid", False)

    def fault(self, name):
        self.send(
            name,
            self.channel.currentData(),
            self.fault_kind.currentData(),
            self.value.text(),
        )

    def adjust(self, value):
        self.demand.setText(f"{value} %")
        self.send("throttle", value / 100)

    def mark(self):
        if self.add_marker.isEnabled() and self.marker.text().strip():
            self.send("marker", self.marker.text().strip())

    def record_click(self):
        if self.frame:
            if self.frame.recording:
                self.send("stop")
            else:
                self.send("record", self.run_name.text().strip())

    def inspect_run(self):
        f = self.frame
        if f and f.recording_path:
            self.recordingReady.emit(Path(f.recording_path))

    def _show_error(self, message):
        self.notice.show()
        prop(self.notice, "tone", "bad")
        self.notice.setText(message)

    def failure(self, message):
        self._show_error(message)
        self.logged.emit(message, True)

    def ack(self, name, message, ok):
        self.pending.discard(name)
        if name == "inject":
            prop(self.value, "invalid", not ok)
        if name == "marker" and ok:
            self.marker.clear()
        if not ok:
            self.failure(message)
        elif name != "throttle":
            if name == "restart" or not self.frame or not self.frame.restart_required:
                self.notice.hide()
            if name in ("restart", "profile"):
                select(self.mode, "manual")
                with QSignalBlocker(self.throttle):
                    self.throttle.setValue(0)
                self.demand.setText("0 %")
                self.notice.clear()
                self.marker.clear()
                self.suggest()
                prop(self.value, "invalid", False)
                self.charts.reset_cursor()
                self.charts.reset()
            if message:
                self.logged.emit(message, False)
        self.refresh()

    def controls(self):
        f = self.frame
        manual = self.mode.currentData() == "manual"
        running = bool(f and f.progress and not f.result)
        rec = bool(f and f.recording)
        available = bool(f and not self.pending and self.session.isRunning())
        failed = bool(f and f.restart_required)
        ready = available and not failed
        self.engine.setVisible(manual)
        self.runner.setVisible(not manual)
        self.engine.setEnabled(ready and manual and not f.progress)
        self.mode.setEnabled(ready and not running and not rec)
        allow_faults = bool(manual and f and not f.progress and not failed)
        self.tabs.setTabEnabled(1, allow_faults)
        self.faults_button.setEnabled(allow_faults)
        self.step.setEnabled(ready and manual and not f.progress and not f.playing)
        for action in (self.inject, self.clear, self.clear_all, self.fuel_fault):
            action.setEnabled(ready and manual and not f.progress)
        self.run_button.setEnabled(ready and not running and not rec)
        self.scenario.setEnabled(ready and not running)
        self.cancel.setEnabled(ready and running)
        self.record.setEnabled(ready and manual and not f.progress)
        self.restart.setEnabled(available)
        self.run_name.setEnabled(ready and manual and not rec)
        for field in (self.marker, self.add_marker):
            field.setVisible(manual and rec)
            field.setEnabled(ready and manual and rec)
        self.record.setText("Stop rec" if rec else "Record")
        self.record.setToolTip(
            "Stop recording and finalize files" if rec else "Start manual recording"
        )
        self.inspect.setToolTip(
            f.recording_path
            if f and f.recording_path
            else "Inspect finalized recording"
        )
        self.inspect.setEnabled(
            bool(available and not rec and not running and f.recording_path)
        )
        self.play.setEnabled(ready and (running or manual and not f.progress))
        self.play.setText("Pause" if f and f.playing else "Resume")
        if failed:
            reason = (
                "Restart sim clears the failed simulation, history and faults. "
                "Saved recordings are kept."
            )
        elif not manual or (f and f.progress):
            reason = (
                "Return to manual control to change the engine or inject sensor faults."
            )
        elif rec:
            reason = "Stop recording to change engine or timing. Restart sim saves the recording first."
        elif f and f.snapshot.operating_state.value == "FAULT":
            reason = (
                "Reset FADEC requires a stopped rotor and valid sensors. "
                "Restart sim starts over at 0 s."
            )
        elif f and f.snapshot.operating_state.value != "OFF":
            reason = "Engine and timing unlock at OFF. Restart sim starts over at 0 s."
        else:
            reason = ""
        self.play.setToolTip(
            "Use Restart sim to recover." if failed else self.play.text()
        )
        self.setup_hint.setText(
            reason
            or "Changing engines resets the run and clears faults. Both use the same P1000-PRO FADEC."
        )
        for field in self.config:
            field.setEnabled(field is not self.plant and ready and not reason)

    def refresh(self):
        f = self.session.take()
        if not f:
            self.controls()
            return
        previous = self.frame
        self.frame = f
        s = f.snapshot
        self.time.setText(f"{s.simulation_time_s:,.3f} s")
        playback = "RUNNING" if f.playing else "PAUSED"
        state(self.status, "ERROR" if f.restart_required else playback)
        # A frame can arrive before its queued error signal or command acknowledgement.
        if f.plant_error is not None:
            self._show_error(f.plant_error)
        if not previous or previous.model is not f.model:
            self.metadata.setPlainText(
                json.dumps(
                    {"profile": f.profile_info, "plant": f.model}, indent=2, default=str
                )
            )
            self.charts.remove_markers()
        for field, value in zip(
            self.config, (f.profile, s.plant_model_id, s.scheduler_preset)
        ):
            if not field.view().isVisible() and field.currentData() != value:
                select(field, value)
        comparison = bool(f.profile_info.get("compatibility_issues"))
        name = f.profile_info.get("display_name", "Custom engine")
        self.info.setText(
            f"{name}   /   {s.plant_display_name}\n{s.scheduler_preset}   ·   {s.scheduler_base_tick_s * 1000:g} ms   ·   {f.profile_info.get('fidelity', '')}"
            + ("\nComparison only · P1000-PRO FADEC on P550-PRO" if comparison else "")
        )
        prop(self.info, "tone", "warn" if comparison else "")
        rec = f.summary
        self.counts.setVisible(bool(rec and not f.progress))
        if rec:
            mode = (
                "REC"
                if f.recording
                else "SAVED"
                if rec.completion_status == "complete"
                else rec.completion_status.upper()
            )
            self.counts.setText(
                f"{mode}    {rec.telemetry_sample_count} samples   ·   {rec.event_count} events"
            )
            self.counts.setToolTip(f.recording_path)
        if f.progress:
            p = f.progress
            self.scenario_detail.setText(
                f"{p.scenario_id}   {p.execution_state.value}   {p.current_simulation_time_s:.2f} / {p.maximum_duration_s:g} s\n"
                f"{p.completed_action_count} actions executed   ·   {f.result.overall_status.value if f.result else 'Pending verification'}"
            )
        else:
            self.scenario_detail.setText("Ready to run an isolated procedure")
        self.values[0].setText(s.operating_state.value)
        state(self.values[1], s.aggregate_sensor_health.value)
        self.values[2].setText(s.active_protection_limiter.value.replace("_", " "))
        for widget, value in zip(
            self.values[3:],
            (
                number(s.validated_rotor_speed_rpm),
                number(s.validated_exhaust_temperature_c, 1),
                number(s.allowed_fuel_command, 3),
                number(s.estimated_thrust_n, 1),
            ),
        ):
            widget.setText(value)
        for i, field in enumerate(("rotor_speed_rpm", "exhaust_temperature_c"), 1):
            for source, prefix in (
                ("Truth", ""),
                ("Measured", "measured_"),
                ("Validated", "validated_"),
            ):
                self.sensor_labels[source, i].setText(
                    number(getattr(s, prefix + field), i - 1)
                )
            ch = "rotor_speed" if i == 1 else "exhaust_temperature"
            health = self.sensor_labels["Health", i]
            state(health, getattr(s, ch + "_health").value)
            health.setToolTip(getattr(s, ch + "_diagnostic_reason").value)
            self.sensor_labels["Period", i].setText(
                f"{getattr(s, ch + '_sensor_sample_period_s') * 1000:g} ms"
            )
        self.fuel_status.setText(
            "Fuel loss active" if f.fuel_loss else "Fuel delivery normal"
        )
        prop(self.fuel_status, "tone", "bad" if f.fuel_loss else "")
        self.fuel_fault.setText(
            "Restore fuel delivery" if f.fuel_loss else "Simulate fuel loss"
        )
        self.current_fault.setText(
            f"RPM   {f.sensor_faults[0]}\nEGT   {f.sensor_faults[1]}"
            + ("\nPaused · Step or resume to sample changes." if not f.playing else "")
        )
        self.protection.setText(
            f"Target   {number(s.speed_setpoint_rpm)} rpm\nFuel     {s.requested_fuel_command:.3f} requested  /  {s.allowed_fuel_command:.3f} applied\n"
            f"Starter  {int(s.starter_commanded)}    Ignition  {int(s.ignition_commanded)}    Cutoff  {int(s.protection_hard_cutoff_active)}\n"
            f"EGT limit  {s.egt_maximum_temperature_c:g} °C    Overspeed  {int(s.hard_overspeed_active)}"
        )
        self.diagnostics()
        self.controls()
        if self.isVisible():
            self.render_plots(f)
        self.updated.emit(f)

    def render_plots(self, f):
        t = f.history["times_s"]
        if not len(t):
            for line, _, _ in self.charts.lines.values():
                line.clear()
            self.charts.cursor.setText(
                "Start the engine or resume to collect live samples."
            )
            return
        if self.charts.cursor.text().startswith("Start the engine"):
            self.charts.reset_cursor()
        for key, (line, _, _) in self.charts.lines.items():
            line.setData(
                t,
                f.history[key],
                connect="finite",
                symbol="o" if len(t) == 1 and isfinite(f.history[key][0]) else None,
                symbolSize=T.unit * 2,
                symbolBrush=line.opts["pen"].color(),
                symbolPen=None,
            )
        s = f.snapshot
        for item, bound in (
            (self.intervene, s.egt_intervention_temperature_c),
            (self.limit, s.egt_maximum_temperature_c),
        ):
            item.setData([t[0], t[-1]], [bound, bound])
        if self.charts.tracking:
            end = max(2.0, float(t[-1]))
            self.charts.plots[0].setXRange(max(0, end - self.window_s), end, padding=0)
        if getattr(self, "_events", None) != f.events:
            self._events = f.events
            self.charts.remove_markers()
            for e in f.events[-50:]:
                if e.event_type.value in (
                    "SENSOR_FAULT_INJECTED",
                    "ENGINE_STATE_CHANGED",
                    "SAFETY_FUEL_CUTOFF",
                ):
                    self.charts.marker(
                        self.charts.plots[0],
                        e.simulation_time_s,
                        e.message,
                        e.severity.value == "CRITICAL",
                    )
