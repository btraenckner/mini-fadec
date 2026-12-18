"""Views over the controlled catalogue, achieved trace and immutable run artifacts."""

from html import escape

from PySide6.QtWidgets import QTextBrowser

from simulation.campaigns.evidence import read_object
from simulation.ui.design import T
from simulation.ui.widgets import (
    Page,
    Table,
    button,
    combo,
    display,
    label,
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
                ("campaign", "Campaign", 220),
                ("key", "Package directory", 470),
            ],
            mono=("stamp", "campaign", "key"),
            search="Find a package by date, campaign or ID",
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
            if len(stamp) == 16:
                stamp = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}   {stamp[9:11]}:{stamp[11:13]}:{stamp[13:15]}"
            rows.append(
                dict(
                    stamp=stamp,
                    campaign=name.rpartition("_")[0],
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


class Cases(Page):
    def __init__(self, shell):
        super().__init__("Test cases")
        self.shell = shell
        self.trace = button("Requirements", self.links, "source-branch")
        self.plan = button(
            "Plan selected test", self.select, "playlist-plus", "primary"
        )
        self.top.addWidget(self.trace)
        self.top.addWidget(self.plan)
        self.tests = Table(
            [
                ("test", "Test ID", 142),
                ("verdict", "Verdict", 160),
                ("title", "Objective", 286),
                ("implementation_status", "Implementation", 205),
                ("scenario_ids", "Scenarios", 230),
            ],
            mono=("test", "scenario_ids"),
            search="Search tests, objectives and scenarios",
            filter_key="verdict",
        )
        self.details = QTextBrowser()
        self.details.setAccessibleName(
            "Controlled test procedure and acceptance criteria"
        )
        self.details.document().setDocumentMargin(T.inset)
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
        self.tests.replace(
            [{**lookup.get(t["test"], {}), **t} for t in m.trace["tests"]]
        )

    def show_details(self, t):
        self.plan.setEnabled(
            bool(t and not self.shell.model.busy and t.get("scenario_ids"))
        )
        self.trace.setEnabled(bool(t))
        if not t:
            self.details.clear()
            return
        text = f"<b>{escape(t['test'])} &nbsp; / &nbsp; {escape(t['title'])}</b><p>{escape(t.get('purpose', ''))}</p>"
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

    def links(self):
        t = self.tests.current()
        if t:
            self.shell.go("Traceability")
            self.shell.trace.requirements.choose("test", t["test"])

    def select(self):
        self.shell.campaigns.select_case(self.tests.current()["test"])


class Trace(Page):
    def __init__(self, shell):
        super().__init__("Requirements and traceability")
        self.shell = shell
        self.case = button("View test", self.view_test, "clipboard-list-outline")
        self.inspect = button("Investigate", self.investigate, "chart-line", "primary")
        self.top.addWidget(self.case)
        self.top.addWidget(self.inspect)
        self.requirements = Table(
            [
                ("requirement", "Requirement", 190),
                ("verdict", "Verdict", 177),
                ("test", "Test case", 155),
                ("criticality", "Class", 124),
                ("scope", "In scope", 98),
                ("title", "Objective", 295),
            ],
            mono=("requirement", "test"),
            search="Find requirement, case, class or objective",
            filter_key="verdict",
        )
        self.criteria = label("", "secondary", True)
        self.links = Table(
            [
                ("execution_id", "Run", 103),
                ("scenario", "Scenario", 173),
                ("evidence_status", "Evidence", 176),
                ("evaluator", "Evaluator", 312),
                ("measured", "Measured", 110),
                ("margin", "Margin", 92),
            ],
            mono=("scenario", "execution_id", "evaluator", "measured", "margin"),
            empty="No matching evidence links.",
        )
        self.requirements.changed.connect(self.describe)
        self.diagnostic = label("", "mono", True)
        self.links.changed.connect(self.show_link)
        self.links.activated.connect(lambda _: self.investigate())
        self.requirements.activated.connect(lambda _: self.investigate())
        lower, box = panel("Acceptance and evidence")
        box.addWidget(self.criteria)
        box.addWidget(self.links, 1)
        box.addWidget(self.diagnostic)
        self.body.addWidget(split([self.requirements, lower], [380, 238], True), 1)

    def update_data(self):
        self.requirements.replace(
            [
                dict(
                    r, test=", ".join(r["tests"]), scope="Yes" if r["selected"] else "—"
                )
                for r in self.shell.model.trace["requirements"]
            ]
        )

    def show_link(self, r):
        self.inspect.setEnabled(bool(r.get("evidence")))
        self.diagnostic.setText(r.get("message", ""))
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
        self.criteria.setText(
            (
                f"{r['method']}   /   {rows[0]['acceptance']}   {r['gap']}"
                if rows
                else ""
            )
        )
        self.links.replace(rows)

    def view_test(self):
        case = self.requirements.current()["tests"][0]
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
            from simulation.configuration.profiles import get_engine_profile

            self.data["engine_definition"] = get_engine_profile(
                m.campaign.engine_profile
            ).engine_definition.to_dict()
            self.data["engine_definition"]["plant"] = m.plan.scenarios[
                0
            ].plant_config_override
            from simulation.scenarios.serialization import definition_to_dict

            self.data["engine_definition"] = definition_to_dict(
                self.data["engine_definition"]
            )
            self.data["plan"] = vars(m.plan.campaign)
        plant = self.data["plant"]
        self.summary.setText(
            f"{plant['plant_model_id']}    /    {self.data['profile_fidelity']}    ·    "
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
