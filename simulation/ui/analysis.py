"""Read-only native plot and evidence browser."""

from html import escape
from pathlib import Path
from uuid import uuid4

from PySide6.QtWidgets import QCheckBox, QFileDialog, QTabWidget

from simulation.telemetry.signals import SIGNAL_UNITS, signal_label
from simulation.tools.analysis import differences, load_recording
from simulation.tools.comparison import bounds, comparison_figure, export_plot
from simulation.ui.charts import Charts, pen
from simulation.ui.design import T, signal_role
from simulation.ui.widgets import Page, Table, button, combo, label, row, split


def review_status(record):
    """Do not show an unqualified pass when samples or metadata are incomplete."""
    if record.verdict == "PASS" and record.warnings:
        return "INCOMPLETE"
    return record.verdict


def preferred_signal(record, check):
    definition = record.definitions.get(check, {})
    return definition.get("signal") or {
        "AccelerationLimitRequirementEvaluator": "rotor_acceleration_rpm_per_s",
        "TrueEgtWithinConfiguredLimitRequirementEvaluator": "exhaust_temperature_c",
        "EgtLimiterCharacteristicRequirementEvaluator": "validated_exhaust_temperature_c",
        "StateReachedWithinRequirementEvaluator": "validated_rotor_speed_rpm",
    }.get(definition.get("type"), "allowed_fuel_command")


class SignalPage(Page):
    def __init__(self, shell):
        super().__init__("Signal analysis")
        self.shell = shell
        self.records = []
        self.pinned = None
        self.run = combo("Recorded run")
        self.run.activated.connect(lambda i: self.select_run(self.run.itemData(i)))
        self.open_file = button("Load recording", self.browse, "folder-open-outline")
        self.pin = button("Pin reference", self.toggle_pin, "pin-outline")
        self.charts = Charts()
        self.reset = button("Reset view", self.charts.reset, "fit-to-screen-outline")
        self.export = button("Export PNG", self.save, "tray-arrow-down")
        for w in [self.open_file, self.pin, self.reset, self.export]:
            self.top.addWidget(w)
        self.body.addWidget(self.run)
        self.info = label(
            "Choose a recorded run from Evidence or load a directory containing metadata.json, telemetry.csv and events.csv.",
            "secondary",
            True,
        )
        self.body.addWidget(self.info)
        self.signal = combo("Numeric signal")
        self.align = combo("Align to recorded event")
        self.check = combo("Focus on recorded check")
        for control in (self.signal, self.align, self.check):
            control.view().setMinimumWidth(2 * T.sidebar)
        self.mark = QCheckBox("Events")
        self.mark.setChecked(True)
        self.mark.setToolTip("Show the selected event type and diagnostic transitions")
        self.mark.toggled.connect(self.draw)
        self.body.addLayout(
            row((self.signal, 4), (self.align, 3), (self.check, 4), self.mark)
        )
        self.issues = label("", "secondary", True)
        self.issues.hide()
        self.body.addWidget(self.issues)
        self.events = Table(
            [
                ("run", "Run", 62),
                ("time", "Time [s]", 108),
                ("severity", "Level", 132),
                ("event", "Event", 288),
                ("message", "Description", 310),
            ],
            mono=("event",),
            search="Filter events",
            filter_key="severity",
            empty="No events were recorded.",
        )
        self.events.activated.connect(self.focus_event)
        self.criteria = Table(
            [
                ("run", "Run", 56),
                ("id", "Evaluator", 295),
                ("status", "Verdict", 172),
                ("measured", "Measured", 113),
                ("margin", "Margin", 98),
                ("window", "Window [s]", 160),
                ("message", "Diagnostic", 184),
            ],
            mono=("id", "measured", "margin", "window"),
            search="Filter checks",
            filter_key="status",
        )
        self.criteria.activated.connect(self.focus_check)
        self.configuration = Table(
            [
                ("field", "Configuration", 300),
                ("r1", "Recording 1", 300),
                ("r2", "Recording 2", 300),
            ],
            mono=("r1", "r2"),
            search="Filter configuration",
        )
        tabs = QTabWidget()
        tabs.addTab(self.criteria, "Checks and margins")
        tabs.addTab(self.events, "Recorded events")
        tabs.addTab(self.configuration, "Configuration")
        self.panes = split([self.charts, tabs], [335, 266], True)
        self.body.addWidget(self.panes, 1)
        self.body.addStretch()
        for w in (self.signal, self.align, self.check):
            w.activated.connect(self.draw)
        self.available(False)

    def available(self, value):
        if not value:
            self.records = []
            self.charts.clear()
            if hasattr(self.shell, "analysis"):
                self.shell.update_header()
        self.body.setStretch(self.body.count() - 1, 0 if value else 1)
        for w in (self.signal, self.align, self.check, self.mark, self.panes):
            w.setVisible(value)
        for w in (self.pin, self.reset, self.export):
            w.setEnabled(value)

    def update_runs(self):
        m = self.shell.model
        self.run.clear()
        self.run.addItem("Select a campaign run or load a recording…", None)
        for i, r in enumerate(m.summary["runs"] if m.summary else []):
            self.run.addItem(
                f"{r['execution_id']}    /    {r['scenario_id']}    ·    seed {r['seed']}    ·    repeat {r['repetition']}    ·    {r['verdict']}",
                i,
            )
        self.run.setEnabled(self.run.count() > 1)
        self.records = []
        self.info.setText("Select a campaign run above, or load a recording from disk.")
        self.issues.hide()
        self.available(False)

    def browse(self):
        root = QFileDialog.getExistingDirectory(
            self, "Open recording directory", str(self.shell.model.root.parent)
        )
        if root:
            self.run.setCurrentIndex(0)
            self.load(Path(root))

    def select_run(self, index, rid=None):
        if self.shell.locked():
            return
        if index is None:
            self.update_runs()
            self.shell.update_header()
            return
        self.available(False)
        model = self.shell.model
        self.run.setCurrentIndex(self.run.findData(index))
        model.change_run(index - model.run_index)
        try:
            self.load(model.run_directory(), rid)
        except (ValueError, OSError) as exc:
            self.available(False)
            self.info.setText(str(exc))
            self.shell.note(str(exc), True)

    def load(self, path, rid=None):
        if self.shell.locked():
            return
        self.available(False)
        self.info.setText(f"Loading {path.name}…")
        self.info.setToolTip(str(path))
        self.issues.hide()

        def failed(message):
            self.info.setText(message)
            self.shell.note(message, True)

        self.shell.background(
            lambda: load_recording(path), lambda r: self.present(r, rid), failed
        )

    def toggle_pin(self):
        r = self.records[-1]
        self.pinned = None if self.pinned else r
        self.pin.setText("Unpin reference" if self.pinned else "Pin reference")
        self.pin.setToolTip(
            str(r.directory)
            if self.pinned
            else "Keep this recording for comparison across packages"
        )
        self.present(r, self.check.currentData())

    def present(self, r, rid):
        self.records = [r]
        if self.pinned and self.pinned.directory != r.directory:
            self.records.insert(0, self.pinned)
        self.available(True)
        self.shell.update_header()
        self.info.setText(
            "     |     ".join(
                f"R{i}   {rec.metadata.get('scenario_id') or rec.directory.name}   /   "
                f"{rec.metadata.get('plant_model_id')}   ·   {rec.period_s * 1000:g} ms   ·   {review_status(rec).replace('_', ' ')}"
                for i, rec in enumerate(self.records, 1)
            )
        )
        self.info.setToolTip("\n".join(str(rec.directory) for rec in self.records))
        self.signal.clear()
        self.check.clear()
        self.check.addItem("All relevant checks", None)
        self.align.clear()
        self.align.addItem("Simulation time", None)
        signals = set.intersection(*(set(rec.signals) for rec in self.records))
        for name in sorted(signals, key=signal_label):
            self.signal.addItem(signal_label(name), name)
        wanted = preferred_signal(r, rid) if rid else "validated_rotor_speed_rpm"
        self.signal.setCurrentIndex(max(0, self.signal.findData(wanted)))
        events = []
        checks = []
        for i, rec in enumerate(self.records, 1):
            for e in rec.events:
                events.append(
                    dict(
                        run=f"R{i}",
                        time=float(e["simulation_time_s"]),
                        severity=e["severity"],
                        event=e["event_type"],
                        message=e["message"],
                    )
                )
            for c in rec.checks():
                key = c["requirement_id"]
                start, end = rec.window(c)
                checks.append(
                    dict(
                        run=f"R{i}",
                        id=key,
                        status=c["status"],
                        message=c["message"],
                        measured=c["evidence"].get("measured_value"),
                        margin=c["evidence"].get("margin"),
                        window=f"{start:.3f} – {end:.3f}"
                        if start is not None and end is not None
                        else "—",
                    )
                )
                if i == len(self.records):
                    self.check.addItem(key, key)
        self.check.setCurrentIndex(max(0, self.check.findData(rid)))
        for kind in sorted(
            set.intersection(
                *({e["event_type"] for e in rec.events} for rec in self.records)
            )
        ):
            self.align.addItem(kind.replace("_", " "), kind)
        self.events.replace(events)
        self.configuration.view.setColumnHidden(2, len(self.records) < 2)
        checks.sort(key=lambda c: (c["id"] != rid, c["status"] == "PASS"))
        self.criteria.replace(checks)
        if rid:
            self.criteria.choose("id", rid)
        configs = [rec.configuration() for rec in self.records]
        self.configuration.replace(
            [
                {"field": k, **{f"r{i}": c.get(k) for i, c in enumerate(configs, 1)}}
                for k in configs[0]
            ]
        )
        self.draw()

    def focus_check(self, item):
        if item and self.check.findData(item["id"]) >= 0:
            self.check.setCurrentIndex(self.check.findData(item["id"]))
            self.signal.setCurrentIndex(
                max(
                    0,
                    self.signal.findData(
                        preferred_signal(self.records[-1], item["id"])
                    ),
                )
            )
            self.draw()

    def focus_event(self, item):
        if item and self.charts.plots:
            t = item["time"] - self.records[int(item["run"][1:]) - 1].origin(
                self.align.currentData()
            )
            self.charts.plots[0].setXRange(t - 0.25, t + 0.25)

    def draw(self, *_):
        if not self.records:
            return
        self.charts.clear()
        key = self.signal.currentData()
        rid = self.check.currentData()
        align = self.align.currentData()
        notes = []
        diff = differences(self.records)
        if diff:
            notes.append("Different settings   " + ", ".join(diff))
        try:
            if not key:
                raise ValueError(
                    "No compatible numeric signals. Unpin the reference to inspect this recording alone."
                )
            plot = self.charts.add(
                "Value",
                SIGNAL_UNITS[key],
                True,
                f"Time from {align} [s]" if align else "Simulation time [s]",
            )
            for i, rec in enumerate(self.records, 1):
                notes.extend(f"R{i}  {w}" for w in rec.warnings)
                origin = rec.origin(align)
                x, y = rec.curve(key, origin)
                role = signal_role(key)
                line = self.charts.trace(
                    plot,
                    i,
                    f"R{i}  {escape(str(rec.metadata.get('plant_model_id', 'samples')))}",
                    role,
                    i > 1,
                )
                line.setData(x, y, connect="finite")
                selected = [
                    c for c in rec.checks() if not rid or c["requirement_id"] == rid
                ]
                if rid and not selected:
                    notes.append(f"R{i} lacks {rid}")
                for c in selected:
                    limits = bounds(rec, c, key)
                    if not limits and not rid:
                        continue
                    a, b = rec.window(c)
                    left = (a if a is not None else rec.times[0]) - origin
                    right = (b if b is not None else rec.times[-1]) - origin
                    if a is not None and b is not None:
                        self.charts.window(plot, left, right)
                    for name, v in limits:
                        plot.plot(
                            [left, right],
                            [v, v],
                            pen=pen("threshold"),
                            name=f"R{i} {name} {v:g}",
                        )
                    if c["status"] != "PASS":
                        stamp = c["evidence"].get("first_violation_time_s")
                        if stamp is None:
                            stamp = c["evidence"].get("evaluation_time_s")
                        if stamp is not None:
                            self.charts.marker(
                                plot,
                                stamp - origin,
                                c["requirement_id"] + " " + c["status"],
                                True,
                            )
                        notes.append(
                            f"R{i}   {c['requirement_id']}   {c['status'].replace('_', ' ')}"
                        )
                if self.mark.isChecked():
                    for event in rec.events:
                        kind = event["event_type"]
                        if (
                            kind
                            in (
                                align,
                                "SENSOR_FAULT_INJECTED",
                                "ENGINE_STATE_CHANGED",
                                "SAFETY_FUEL_CUTOFF",
                            )
                            or event["severity"] == "CRITICAL"
                        ):
                            self.charts.marker(
                                plot,
                                float(event["simulation_time_s"]) - origin,
                                f"R{i}  {event['message']}",
                            )
            self.charts.fit_legend(plot)
            self.charts.reset()
            self.export.setEnabled(True)
        except (KeyError, ValueError, TypeError) as exc:
            self.charts.clear()
            notes.append(str(exc))
            self.export.setEnabled(False)
        self.issues.setVisible(bool(notes))
        self.issues.setText("    ·    ".join(notes))
        self.issues.setToolTip("\n".join(notes))

    def save(self):
        name = self.signal.currentData()
        dest = self.shell.model.root / "plots" / f"{name}_{uuid4().hex[:8]}.png"
        records = self.records.copy()
        anchor = self.align.currentData()
        rid = self.check.currentData()

        def render():
            fig = comparison_figure(
                records, [name], align_event=anchor, requirement=rid, static=True
            )
            export_plot(fig, dest)
            return dest

        self.shell.background(
            render,
            lambda path: self.shell.note("Saved " + str(path)),
            message="Exporting plot…",
        )
