"""Configuration editing and progress views for the existing campaign service."""

import json
from dataclasses import asdict, replace

from PySide6.QtCore import QIODevice, QSaveFile

from PySide6.QtWidgets import (
    QFileDialog,
    QGridLayout,
    QLineEdit,
    QProgressBar,
    QSpinBox,
)

from simulation.campaigns.config import CAMPAIGNS, load_campaign
from simulation.configuration.profiles import list_engine_profiles
from simulation.paths import data_root
from simulation.plants.types import PlantModelKind
from simulation.scheduling.presets import list_scheduler_presets
from simulation.ui.widgets import (
    Page,
    Table,
    button,
    combo,
    label,
    panel,
    prop,
    row,
    select,
    state,
)


class Campaigns(Page):
    def __init__(self, shell):
        super().__init__("Test campaigns")
        self.shell = shell
        self.model = shell.model
        self.file = button("Load JSON", self.from_file, "file-code-outline")
        self.save = button("Save JSON", self.save_plan, "content-save-outline")
        self.review = button(
            "View results", lambda: shell.go("Evidence"), "file-document-outline"
        )
        self.cancel = button("Cancel", shell.cancel, "stop", "danger")
        self.run = button(
            "Run campaign",
            shell.start_campaign,
            "play",
            "primary",
            "Run the validated plan in an isolated worker",
        )
        self.top.addWidget(self.file)
        self.top.addWidget(self.save)
        self.top.addWidget(self.review)
        self.top.addWidget(self.cancel)
        self.top.addWidget(self.run)
        self.controls, box = panel("Next execution")
        self.options = dict(CAMPAIGNS)
        self.preset = combo("Campaign", CAMPAIGNS)
        self.engine = combo(
            "Engine profile",
            [(p.selection_label, p.profile_id) for p in list_engine_profiles()],
        )
        self.plant = combo("Plant backend", [m.value for m in PlantModelKind])
        # Both physical engines use the same integration backend.
        self.plant.setEnabled(False)
        self.scheduler = combo(
            "Scheduler",
            ["scenario", *[p.preset_name for p in list_scheduler_presets()]],
        )
        self.repeat = QSpinBox()
        self.repeat.setRange(1, 2**31 - 1)
        self.repeat.setAccessibleName("Repetitions per seed")
        self.seeds = QLineEdit()
        self.seeds.setAccessibleName("Random seeds")
        self.seeds.setToolTip(
            "Comma-separated non-negative integers. Include seed 0 for formal evidence."
        )
        grid = QGridLayout()
        for i, (name, field) in enumerate(
            [
                ("Campaign", self.preset),
                ("Engine profile", self.engine),
                ("Plant", self.plant),
                ("Timing", self.scheduler),
                ("Seeds", self.seeds),
                ("Repetitions", self.repeat),
            ]
        ):
            grid.addWidget(label(name), i // 3 * 2, i % 3)
            grid.addWidget(field, i // 3 * 2 + 1, i % 3)
            grid.setColumnStretch(i % 3, 1)
        box.addLayout(grid)
        self.validation = label("", "secondary", True)
        box.addWidget(self.validation)
        self.body.addWidget(self.controls)
        self.preset.activated.connect(
            lambda _: self.form(self.options[self.preset.currentData()])
        )
        self.scheduler.activated.connect(self.apply)
        self.engine.activated.connect(self.apply)
        self.seeds.editingFinished.connect(self.apply)
        self.seeds.textEdited.connect(self.unvalidated)
        self.repeat.valueChanged.connect(self.apply)
        self.description = label("", "heading")
        self.status = label("", "heading")
        self.body.addLayout(row(self.description, None, self.status))
        self.progress = QProgressBar()
        self.progress.setAccessibleName("Completed campaign executions")
        self.progress.setTextVisible(False)
        self.body.addWidget(self.progress)
        self.runs = Table(
            [
                ("execution_id", "Run", 120),
                ("scenario_id", "Scenario", 198),
                ("execution", "Execution", 164),
                ("verdict", "Verdict", 160),
                ("seed", "Seed", 75),
                ("repetition", "Repeat", 85),
                ("scheduler", "Scheduler", 200),
            ],
            mono=("execution_id", "scenario_id", "scheduler"),
            search="Filter execution plan",
            filter_key="verdict",
        )
        self.body.addWidget(self.runs, 1)
        self.form(self.model.campaign, initial=True)

    def unvalidated(self):
        self.valid = False
        self.run.setEnabled(False)
        self.save.setEnabled(False)
        self.validation.setText("Press Enter to validate the seed list.")
        prop(self.validation, "tone", "warn")

    def from_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select campaign", str(data_root() / "plans"), "Campaign (*.json)"
        )
        if path:
            try:
                self.form(load_campaign(path))
            except (KeyError, ValueError, OSError, TypeError) as exc:
                self.shell.note(str(exc), True)

    def save_plan(self):
        campaign = self.model.campaign
        default = data_root() / "plans" / f"{campaign.campaign_id}.json"
        try:
            default.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.shell.note(str(exc), True)
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save campaign", str(default), "Campaign (*.json)"
        )
        if not path:
            return
        data = asdict(campaign)
        data.pop("output")  # Reuse the receiving workbench's evidence directory.
        payload = (json.dumps(data, indent=2) + "\n").encode("utf-8")
        file = QSaveFile(path)
        if (
            not file.open(QIODevice.WriteOnly)
            or file.write(payload) != len(payload)
            or not file.commit()
        ):
            self.shell.note(file.errorString(), True)
            return
        self.shell.note(f"Campaign saved to {path}")

    def select_case(self, case):
        self.select_cases((case,))

    def select_cases(self, cases, name=""):
        if self.model.busy:
            return
        try:
            self.model.select_tests(cases, name)
            self.form(self.model.campaign)
            self.shell.go("Test campaigns")
        except (ValueError, RuntimeError, KeyError) as exc:
            self.shell.note(str(exc), True)

    def form(self, c, initial=False):
        from simulation.campaigns.config import validate

        validate(c)
        key = c.campaign_id
        if key in CAMPAIGNS and c != CAMPAIGNS[key]:
            key += "  ·  custom"
        if key not in self.options:
            self.preset.addItem(key, key)
        self.options[key] = c
        select(self.preset, key)
        self.base = c
        select(self.engine, c.engine_profile)
        select(self.plant, c.plant)
        select(self.scheduler, c.scheduler_preset)
        self.repeat.blockSignals(True)
        self.repeat.setValue(c.repetitions)
        self.repeat.blockSignals(False)
        self.seeds.setText(", ".join(map(str, c.seeds)))
        if not initial:
            self.apply()
        else:
            self.valid = True
            self.update_data()

    def apply(self, *_):
        if self.model.busy:
            return
        try:
            try:
                seeds = tuple(int(x.strip()) for x in self.seeds.text().split(","))
            except ValueError as exc:
                raise ValueError(
                    "Provide comma-separated integer seeds, for example 0, 1, 2."
                ) from exc
            c = replace(
                self.base,
                engine_profile=self.engine.currentData(),
                software_configuration=self.base.software_configuration
                if self.engine.currentData() == self.base.engine_profile
                else "profile",
                plant=self.plant.currentData(),
                scheduler_preset=self.scheduler.currentData(),
                repetitions=self.repeat.value(),
                seeds=seeds,
            )
            if replace(c, output=str(self.model.root)) != self.model.campaign:
                self.model.configure(c)
            elif self.model.summary and self.valid:
                self.update_data()
                return
        except (ValueError, KeyError, RuntimeError, TypeError) as exc:
            self.valid = False
            self.validation.setText(str(exc))
            prop(self.validation, "tone", "bad")
            prop(self.seeds, "invalid", "seed" in str(exc) or "int()" in str(exc))
            self.run.setEnabled(False)
            self.save.setEnabled(False)
            self.runs.replace([])
            self.description.setText("Plan requires correction")
            state(self.status, "NOT_RUN")
            self.progress.hide()
            return
        self.valid = True
        prop(self.seeds, "invalid", False)
        self.shell.populate()

    def update_data(self):
        m = self.model
        busy = m.busy
        self.controls.setEnabled(not busy)
        self.file.setEnabled(not busy)
        self.save.setEnabled(not busy and self.valid)
        self.cancel.setVisible(busy)
        self.cancel.setEnabled(m.status != "CANCELLING")
        self.run.setVisible(not busy)
        self.review.setVisible(bool(m.directory))
        self.review.setText(
            "View results" if m.directory == self.shell.executed else "Loaded evidence"
        )
        if not self.valid:
            return
        self.run.setEnabled(not busy)
        plan = m.plan
        selection = ", ".join(plan.campaign.test_cases)
        text = f"{plan.campaign.description}    ·    {plan.campaign.software_configuration}    ·    {len(plan.tests)} tests covered"
        if selection:
            text += f"\nSelected   /   {selection}"
        comparison = bool(plan.profile.compatibility_issues)
        if comparison:
            text += "\nComparison only · The P550-PRO runs with the unchanged P1000-PRO calibration."
        self.validation.setText(text)
        self.validation.setToolTip("Covered tests   /   " + ", ".join(plan.tests))
        prop(self.validation, "tone", "warn" if comparison else "")
        completed = {p.run.execution_id: p.run for p in m.completed}
        current = m.progress
        if current:
            completed[current.run.execution_id] = current.run
        runs = [vars(completed.get(r.execution_id, r)) for r in plan.executions]
        same = m.summary and m.directory and self.shell.executed == m.directory
        if same:
            runs = m.summary["runs"]
        self.progress.setVisible(bool(busy or same))
        self.progress.setRange(0, len(runs))
        done = sum(
            r["execution"] not in ("NOT_RUN", "RUNNING", "CANCELLED") for r in runs
        )
        self.progress.setValue(done)
        self.description.setText(
            f"{done} / {len(runs)} executions"
            if busy or same
            else f"Plan   /   {len(runs)} executions"
        )
        if busy and current:
            self.description.setText(
                f"{current.index} / {len(runs)}    ·    {current.run.scenario_id}    ·    {current.time_s:.3f} / {current.maximum_s:g} s"
            )
        state(self.status, m.status if busy or same else "NOT_RUN")
        key = (m.status, current.index if current else 0, done)
        if not busy or getattr(self, "_previous", None) != key:
            self.runs.replace(runs)
            self._previous = key
