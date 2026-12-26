"""Views over the controlled catalogue, achieved trace and immutable run artifacts."""

from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLineEdit,
    QPlainTextEdit,
    QTextBrowser,
)

from simulation.campaigns.evidence import read_object
from simulation.test_cases import SCRIPT_DIR, SCRIPT_SOURCES, script_name
from simulation.ui.design import T
from simulation.ui.theme import font
from simulation.ui.widgets import (
    Page,
    Table,
    button,
    combo,
    display,
    label,
    layout,
    panel,
    row,
    split,
    state,
)
from simulation.verification.test_cases import fadec_test_case_catalog


class Overview(Page):
    def __init__(self, shell):
        super().__init__("Overview")
        self.shell = shell
        self.top.addWidget(
            button("Live simulation", lambda: shell.go("Live simulation"), "pulse")
        )
        self.top.addWidget(
            button(
                "Plan campaign",
                lambda: shell.go("Test campaigns"),
                "play-circle-outline",
                "primary",
            )
        )
        self.summary, box = panel()
        self.title = label("", "heading")
        self.status = label("", "heading")
        box.addLayout(row(self.title, None, self.status))
        self.config = label("", "mono", True)
        box.addWidget(self.config)
        totals = row()
        self.values = {}
        for name in (
            "PLANNED",
            "IMPLEMENTED",
            "EXECUTED",
            "PASS",
            "FAIL",
            "ERROR",
            "INCOMPLETE",
            "NOT_RUN",
        ):
            from simulation.ui.widgets import layout

            col = layout()
            col.addWidget(label(name.replace("_", " "), "caption"))
            value = label("—", "metric")
            self.values[name] = value
            col.addWidget(value)
            totals.addLayout(col, 1)
        box.addLayout(totals)
        self.body.addWidget(self.summary)
        self.body.addLayout(
            row(
                label("Evidence history", "heading"),
                None,
                button("Refresh", self.history, "refresh"),
                button("Open selected", self.open, "folder-open-outline"),
            )
        )
        self.packages = Table(
            [
                ("stamp", "Created  /  UTC", 190),
                ("campaign", "Campaign", 182),
                ("profile", "Engine profile", 180),
                ("key", "Package directory", 385),
            ],
            mono=("stamp", "campaign", "profile", "key"),
            search="Find a package by date, campaign, engine or ID",
            empty="No packages in this directory. Run a smoke campaign or choose Open package.",
        )
        self.packages.activated.connect(lambda _: self.open())
        self.body.addWidget(self.packages, 1)
        self.directory = label("", "mono", True)
        self.body.addWidget(self.directory)

    def history(self):
        m = self.shell.model
        self.directory.setText(str(m.root.resolve()))
        rows = []
        for path in m.packages():
            stamp, _, name = path.name.partition("_")
            try:
                profile = read_object(path / "campaign.json").get("engine_profile")
            except (OSError, ValueError):
                # Keep damaged or older packages accessible for inspection.
                profile = None
            if len(stamp) == 16:
                stamp = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}   {stamp[9:11]}:{stamp[11:13]}:{stamp[13:15]}"
            rows.append(
                dict(
                    stamp=stamp,
                    campaign=name.rpartition("_")[0],
                    profile=profile or "—",
                    key=path.name,
                    path=path,
                )
            )
        self.packages.replace(rows)
        if m.directory:
            self.packages.choose("key", m.directory.name)

    def open(self):
        path = self.packages.current().get("path")
        if path:
            self.shell.load(path)
        else:
            self.shell.browse()

    def update_data(self):
        m = self.shell.model
        c = m.summary or vars(m.campaign)
        self.title.setText(
            ("Baseline coverage   /   " if m.summary else "Planned coverage   /   ")
            + c["campaign_id"]
        )
        self.config.setText(
            f"{c['engine_profile']}    ·    {c['plant']}    ·    {c['description']}"
        )
        state(self.status, m.status)
        cov = m.trace["coverage"]
        for key, w in self.values.items():
            state(w, key)
            w.setText(str(cov.get(key.lower(), cov["verdicts"].get(key, 0))))
        self.history()


class ScriptPreview(QDialog):
    """Read-only view of the local scripts loaded by this workbench process."""

    def __init__(self, filename, parent):
        super().__init__(parent)
        self.setWindowTitle("Test scripts · Local session")
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.resize(820, 650)
        self.files = combo(
            "Local test script", [f for f in SCRIPT_SOURCES if f != "__init__.py"]
        )
        self.files.setCurrentText(filename)
        self.source = QPlainTextEdit()
        self.source.setAccessibleName("Loaded Python source")
        self.source.setReadOnly(True)
        self.source.setFont(font(mono=True))
        self.source.setLineWrapMode(QPlainTextEdit.NoWrap)
        body = layout(self, margin=T.inset)
        body.addLayout(row((self.files, 1), button("Copy path", self.copy_path)))
        body.addWidget(
            label(
                "Local code loaded at startup. Edit the file in your IDE and restart the workbench to apply changes.",
                "secondary",
                wrap=True,
            )
        )
        body.addWidget(self.source, 1)
        body.addLayout(row(None, button("Close", self.accept)))
        self.files.currentTextChanged.connect(self.show_source)
        self.show_source(filename)

    def show_source(self, filename):
        code = SCRIPT_SOURCES[filename].decode("utf-8")
        self.source.setPlainText(code)
        # Open on the manoeuvre. For shared checks keep the file header visible
        # because it names the scripts that supply their commands.
        if "run = start_recording(" in code:
            first_function = code.partition("\ndef ")[0].count("\n")
            self.source.verticalScrollBar().setValue(first_function)
        self.files.setToolTip(str(SCRIPT_DIR / filename))

    def copy_path(self):
        QApplication.clipboard().setText(str(SCRIPT_DIR / self.files.currentText()))


class Cases(Page):
    def __init__(self, shell):
        super().__init__("Test cases")
        self.shell = shell
        self.script = button("View script", self.view_script, "code-tags")
        self.trace = button("Requirements", self.links, "source-branch")
        self.plan = button(
            "Plan selected test", self.select, "playlist-plus", "primary"
        )
        self.top.addWidget(self.script)
        self.top.addWidget(self.trace)
        self.top.addWidget(self.plan)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Campaign ID (optional)")
        self.name.setAccessibleName("Custom campaign ID")
        self.name.setToolTip(
            "Start with a letter or digit. Use letters, digits, underscores or hyphens."
        )
        self.name.setMaxLength(80)
        self.selection = label("", "secondary")
        self.visible = button("Check visible", self.check_visible)
        self.clear = button("Clear selection", self.clear_selection)
        self.body.addLayout(
            row((self.name, 2), self.visible, self.clear, (self.selection, 3))
        )
        self.tests = Table(
            [
                ("test", "Test ID", 142),
                ("verdict", "Verdict", 160),
                ("title", "Objective", 286),
                ("implementation_status", "Implementation", 205),
                ("scenario_ids", "Scenarios", 230),
            ],
            mono=("test", "scenario_ids"),
            check_key="test",
            search="Search tests, objectives and scenarios",
            filter_key="verdict",
        )
        self.details = QTextBrowser()
        self.details.setAccessibleName(
            "Controlled test procedure and acceptance criteria"
        )
        self.details.document().setDocumentMargin(T.inset)
        self.tests.model.dataChanged.connect(self.update_selection)
        self.tests.view.selectionModel().selectionChanged.connect(self.update_selection)
        self.tests.changed.connect(self.show_details)
        self.tests.activated.connect(lambda _: self.links())
        self.body.addWidget(split([self.tests, self.details], [655, 415]), 1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Keep the procedure and objective readable on laptops. Secondary
        # fields remain searchable and appear in the procedure inspector.
        compact = self.width() < T.sidebar * 7
        for column in (3, 4):
            self.tests.view.setColumnHidden(column, compact)

    def update_data(self):
        m = self.shell.model
        catalog = (
            read_object(m.directory / "catalog.json")
            if m.directory
            else fadec_test_case_catalog().to_dict()
        )
        lookup = {c["test_case_id"]: c for c in catalog["test_cases"]}
        rows = [{**lookup.get(t["test"], {}), **t} for t in m.trace["tests"]]
        for case in rows:
            case["_search"] = " ".join(str(value) for value in case.values())
        self.tests.replace(rows)
        self.update_selection()

    def selected_ids(self):
        # A checked set persists when the visible rows change. With no checks
        # the native row selection also supports Shift and Cmd/Ctrl selection.
        keys = self.tests.model.checked or {
            index.data(Qt.UserRole)
            for index in self.tests.view.selectionModel().selectedRows()
        }
        return tuple(t["test"] for t in self.tests.model.rows if t["test"] in keys)

    def check_visible(self):
        proxy = self.tests.proxy
        keys = {proxy.index(i, 0).data(Qt.UserRole) for i in range(proxy.rowCount())}
        self.tests.model.check_only(self.tests.model.checked | keys)

    def clear_selection(self):
        self.tests.view.clearSelection()
        self.tests.model.check_only(())

    def update_selection(self, *_):
        ids = self.selected_ids()
        n = len(ids)
        checked = bool(self.tests.model.checked)
        self.selection.setText(
            f"{n} checked across filters"
            if checked
            else f"{n} selected   ·   Check tests to keep them across filters"
        )
        self.selection.setToolTip(", ".join(ids))
        self.clear.setEnabled(bool(ids))
        self.visible.setEnabled(self.tests.proxy.rowCount() > 0)
        self.plan.setEnabled(bool(ids) and not self.shell.model.busy)
        self.plan.setText(f"Plan {n} tests" if n > 1 else "Plan selected test")

    def show_details(self, t):
        self.update_selection()
        self.trace.setEnabled(bool(t))
        filename = script_name(t["test"]) if t else None
        self.script.setEnabled(bool(filename))
        if not t:
            self.details.clear()
            return
        text = f"<b>{escape(t['test'])} &nbsp; / &nbsp; {escape(t['title'])}</b><p>{escape(t.get('purpose', ''))}</p>"
        if filename:
            text += f"<p><b>Local script</b><br>simulation/test_cases/{escape(filename)}</p>"
        for title, field in [
            ("Implementation", "implementation_status"),
            ("Scenarios", "scenario_ids"),
            ("Requirements", "linked_requirement_ids"),
            ("Preconditions", "preconditions"),
            ("Procedure", "procedure_steps"),
            ("Acceptance criteria", "acceptance_criteria"),
            ("Termination", "termination_condition"),
            ("Applicability", "applicability_notes"),
            ("Observations", "observed_signals"),
        ]:
            val = t.get(field, [])
            vals = val if isinstance(val, (tuple, list)) else [val]
            text += f"<p><b>{title}</b></p>" + "<br>".join(escape(str(v)) for v in vals)
        self.details.setHtml(text)

    def view_script(self):
        case = self.tests.current()
        if case and (filename := script_name(case["test"])):
            ScriptPreview(filename, self).open()

    def links(self):
        t = self.tests.current()
        if t:
            self.shell.go("Traceability")
            trace = self.shell.trace
            trace.source.setCurrentIndex(0)
            trace.requirements.filter.setCurrentIndex(0)
            trace.requirements.query.setText(t["test"])

    def select(self):
        self.shell.campaigns.select_cases(self.selected_ids(), self.name.text())


class Trace(Page):
    def __init__(self, shell):
        super().__init__("Requirements")
        self.shell = shell
        self.source = combo(
            "Requirement source",
            [("Control software", "control"), ("Engine model · historical", "history")],
        )
        self.source.setMinimumWidth(T.sidebar + T.control * 2)
        self.top.addWidget(self.source)
        self.case = button("View test", self.view_test, "clipboard-list-outline")
        self.inspect = button("Investigate", self.investigate, "chart-line", "primary")
        self.top.addWidget(self.case)
        self.top.addWidget(self.inspect)
        self.requirements = Table(
            [
                ("requirement", "Requirement", 168),
                ("verdict", "Verdict", 165),
                ("title", "Objective", 260),
                ("criticality", "Class", 124),
                ("scope", "In scope", 98),
                ("test", "Test case", 155),
            ],
            mono=("requirement", "test"),
            search="Find a requirement, statement, test or evaluator",
            filter_key="verdict",
        )
        self.details = QTextBrowser()
        self.details.setAccessibleName("Requirement details")
        self.details.document().setDocumentMargin(T.inset)
        self.links = Table(
            [
                ("execution_id", "Run", 103),
                ("scenario", "Scenario", 173),
                ("evidence_status", "Evidence", 157),
                ("evaluator", "Evaluator", 295),
                ("measured", "Measured", 104),
                ("margin", "Margin", 90),
                ("lower", "Lower", 90),
                ("upper", "Upper", 90),
                ("tolerance", "Tolerance", 100),
                ("test", "Test", 150),
                ("execution", "Execution", 130),
                ("profile", "Engine", 215),
                ("plant", "Plant", 190),
                ("scheduler", "Timing", 190),
                ("seed", "Seed", 75),
                ("repetition", "Repeat", 85),
            ],
            mono=(
                "scenario",
                "execution_id",
                "evaluator",
                "measured",
                "margin",
                "test",
            ),
            empty="No matching evidence links.",
        )
        self.requirements.changed.connect(self.describe)
        self.diagnostic = label("", "mono", True)
        self.links.changed.connect(self.show_link)
        self.links.activated.connect(lambda _: self.investigate())
        self.requirements.activated.connect(lambda _: self.investigate())
        self.lower, box = panel("Acceptance and evidence")
        box.addWidget(self.links, 1)
        box.addWidget(self.diagnostic)
        upper = split([self.requirements, self.details], [620, 460])
        self.body.addWidget(split([upper, self.lower], [405, 210], True), 1)
        self.source.currentIndexChanged.connect(self.change_source)

    @property
    def historical(self):
        return self.source.currentData() == "history"

    def change_source(self):
        self.requirements.query.clear()
        self.requirements.filter.setCurrentIndex(0)
        self.update_data()
        self.shell.update_header()

    def update_data(self):
        history = self.historical
        self.lower.setVisible(not history)
        self.requirements.filter.setVisible(not history)
        for column in (1, 3, 4, 5):
            self.requirements.view.setColumnHidden(column, history)
        if history:
            try:
                rows = self.shell.model.historical_requirements()
            except OSError as exc:
                rows = []
                self.shell.note(f"Cannot read the historical requirements. {exc}", True)
        else:
            self.baseline, rows = self.shell.model.requirement_catalogue()
        self.requirements.replace(rows)

    def show_link(self, r):
        self.inspect.setEnabled(bool(r.get("evidence")))
        self.diagnostic.setText(r.get("message") or r.get("gap", ""))
        self.diagnostic.setVisible(bool(self.diagnostic.text()))

    def describe(self, r):
        self.case.setEnabled(bool(r.get("tests")))
        self.inspect.setEnabled(False)
        rows = [
            link
            for link in self.shell.model.trace["matrix"]
            if link["requirement"] == r.get("requirement")
        ]
        rows.sort(key=lambda v: v["evidence_status"] not in ("FAIL", "ERROR"))
        self.links.replace(rows)
        if not r:
            self.details.clear()
            return
        if r.get("historical"):
            note = {
                "EMR-001": "Superseded by the JetCat 19,000–61,500 rpm speed schedule.",
                "EMR-006": "Superseded by the implemented start and shutdown model.",
            }.get(r["requirement"], "Original engine-model requirement.")
            self.details.setHtml(
                f"<b>{escape(r['requirement'])}   ·   Historical reference</b>"
                f"<p>{escape(r['title'])}</p><p>{note}</p>"
                "<p>Outside the control-software acceptance baseline. No verdict is assigned.</p>"
                "<p>Source   /   engine_model_requirements.md</p>"
            )
            return
        baseline = self.baseline
        text = (
            f"<b>{escape(r['requirement'])} &nbsp; / &nbsp; {escape(r['title'])}</b>"
            f"<p>{escape(baseline['baseline_id'])} &nbsp; {escape(baseline['version'])}"
            f" &nbsp; · &nbsp; {escape(baseline['status'])}</p>"
            f"<p>{escape(r['criticality'])} &nbsp; · &nbsp; {escape(r['category'])}"
            f" &nbsp; · &nbsp; {escape(r['verification_method'])}</p>"
        )
        fields = [
            ("Statement", "statement"),
            ("Acceptance criteria", "acceptance_criteria"),
            ("Rationale", "rationale"),
            ("Verdict", "verdict"),
            ("Evidence gap", "gap"),
            ("Coverage", "coverage"),
            ("In scope", "selected"),
            ("Implemented", "implemented"),
            ("Executed", "executed"),
            ("Planned tests", "planned_test_case_ids"),
            ("Scenarios", "scenario_ids"),
            ("Evaluators", "executable_requirement_ids"),
            ("Applicability", "applicability"),
            ("Source", "source"),
        ]
        for title, field in fields:
            value = r[field]
            if isinstance(value, bool):
                value = "Yes" if value else "No"
            text += f"<p><b>{title}</b><br>{escape(display(value))}</p>"
        self.details.setHtml(text)

    def view_test(self):
        case = (
            self.links.current().get("test") or self.requirements.current()["tests"][0]
        )
        self.shell.go("Test cases")
        self.shell.cases.tests.choose("test", case)

    def investigate(self):
        link = self.links.current()
        if link.get("evidence"):
            self.shell.reports.select(link["execution_id"], link["evaluator"])


class Reports(Page):
    def __init__(self, shell):
        super().__init__("Evidence and reports")
        self.shell = shell
        self.artifact_buttons = []
        for text, file, glyph in (
            ("Report", "report.md", "file-document-outline"),
            ("Matrix", "matrix.csv", "table"),
            ("Manifest", "manifest.json", "code-json"),
        ):
            b = button(
                text,
                lambda path=file: shell.open_file(shell.model.directory / path),
                glyph,
            )
            self.top.addWidget(b)
            self.artifact_buttons.append(b)
        self.body.addLayout(
            row(
                label("Executions", "heading"),
                None,
                button(
                    "Previous package", lambda: shell.browse_relative(1), "chevron-left"
                ),
                button(
                    "Next package", lambda: shell.browse_relative(-1), "chevron-right"
                ),
            )
        )
        self.runs = Table(
            [
                ("execution_id", "Run", 117),
                ("scenario_id", "Scenario", 196),
                ("verdict", "Verdict", 164),
                ("execution", "Execution", 164),
                ("seed", "Seed", 77),
                ("repetition", "Repeat", 85),
                ("scheduler", "Scheduler", 202),
            ],
            search="Find a run or scenario",
            filter_key="verdict",
            mono=("execution_id", "scenario_id", "scheduler"),
            empty="Open a verified package or execute a campaign to review results.",
        )
        detail, box = panel()
        self.open_run = button("Run report", self.run_report, "file-document-outline")
        self.investigate = button("Investigate", self.analyze, "chart-line", "primary")
        self.name = label("Evaluator results", "heading")
        box.addLayout(row(self.name, None, self.open_run, self.investigate))
        self.checks = Table(
            [
                ("requirement_id", "Evaluator", 326),
                ("status", "Verdict", 175),
                ("value", "Measured", 120),
                ("margin", "Margin", 100),
                ("message", "Diagnostic", 320),
            ],
            search="Find an evaluator or diagnostic",
            filter_key="status",
            mono=("requirement_id", "value", "margin"),
            empty="No evaluator results for this execution.",
        )
        box.addWidget(self.checks, 1)
        self.message = label("", "mono", True)
        box.addWidget(self.message)
        self.runs.changed.connect(self.show_run)
        self.checks.changed.connect(self.describe)
        self.checks.activated.connect(lambda _: self.analyze())
        self.runs.activated.connect(lambda _: self.analyze())
        self.body.addWidget(split([self.runs, detail], [290, 350], True), 1)

    def update_data(self):
        m = self.shell.model
        for action in self.artifact_buttons:
            action.setEnabled(bool(m.directory))
        target = m.run if m.summary else None
        self.runs.replace(m.summary["runs"] if m.summary else [])
        if target:
            self.runs.choose("execution_id", target["execution_id"])

    def select(self, execution, evaluator):
        self.shell.go("Evidence")
        self.runs.choose("execution_id", execution)
        self.checks.choose("requirement_id", evaluator)

    def show_run(self, r):
        self.open_run.setEnabled(bool(r.get("directory")))
        self.investigate.setEnabled(bool(r.get("directory")))
        self.name.setText(
            f"{r.get('execution_id', '')}   {r.get('scenario_id', '')}   /   Evaluators"
            if r
            else "Evaluator results"
        )
        rows = [
            dict(
                c,
                value=c["evidence"].get("measured_value"),
                margin=c["evidence"].get("margin"),
            )
            for c in r.get("results", [])
        ]
        self.checks.replace(sorted(rows, key=lambda c: c["status"] == "PASS"))
        if not rows:
            self.message.setText(r.get("diagnostic", ""))

    def describe(self, c):
        ev = c.get("evidence", {})
        self.message.setText(
            (
                f"{c['message']}    ·    Lower {display(ev.get('lower_limit'))}   Upper {display(ev.get('upper_limit'))}   "
                f"Tolerance {display(ev.get('tolerance'))}    ·    First violation [s] {display(ev.get('first_violation_time_s'))}"
            )
            if c
            else ""
        )

    def index(self):
        return self.shell.model.summary["runs"].index(self.runs.current())

    def run_report(self):
        m = self.shell.model
        m.change_run(self.index() - m.run_index)
        self.shell.open_file(m.run_directory() / "report.md")

    def analyze(self):
        if self.runs.current().get("directory"):
            self.shell.go("Signal analysis")
            self.shell.analysis.select_run(
                self.index(), self.checks.current().get("requirement_id")
            )


def fields(obj, prefix=""):
    if isinstance(obj, dict):
        for key, value in obj.items():
            yield from fields(value, f"{prefix}.{key}" if prefix else key)
    elif isinstance(obj, (list, tuple)):
        for i, value in enumerate(obj):
            yield from fields(value, f"{prefix}[{i}]")
    else:
        yield dict(key=prefix, value=obj)


class Configuration(Page):
    def __init__(self, shell):
        super().__init__("Model and configuration")
        self.shell = shell
        self.section = combo("Configuration section")
        self.section.setMinimumWidth(T.sidebar * 2)
        self.top.addWidget(self.section)
        self.summary = label("", "secondary", True)
        self.body.addWidget(self.summary)
        self.table = Table(
            [("key", "Parameter", 490), ("value", "Recorded or configured value", 430)],
            mono=("key", "value"),
            search="Filter parameters, versions and values",
        )
        self.body.addWidget(self.table, 1)
        assumptions, box = panel("Intended use and limitations")
        self.note = label("", "secondary", True)
        box.addWidget(self.note)
        self.body.addWidget(assumptions)
        self.section.activated.connect(self.show_section)

    def update_data(self):
        m = self.shell.model
        self.data = m.model_information()
        if not m.directory:
            self.data["plan"] = vars(m.plan.campaign)
        plant = self.data["plant"]
        engine = self.data.get("engine_definition", {}).get(
            "display_name", "Custom engine"
        )
        self.summary.setText(
            f"{engine}    /    {plant['plant_model_id']}    ·    {self.data['profile_fidelity']}    ·    "
            + ("Recorded configuration" if m.directory else "Next campaign")
        )
        self.note.setText(
            "   ·   ".join(
                (
                    *plant.get("model_assumptions", []),
                    *plant.get("model_limitations", []),
                )
            )
        )
        self.section.clear()
        for key in [
            "plant",
            "software_configuration",
            "engine_definition",
            "compatibility_issues",
            "schedulers",
            "git",
            "dependencies",
            "plan",
        ]:
            if key in self.data:
                self.section.addItem(key.replace("_", " ").title(), key)
        self.show_section()

    def show_section(self, *_):
        self.table.replace(fields(self.data[self.section.currentData()]))
