"""Presentation state for browsing a plan and immutable recorded evidence."""

import re
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event

from simulation.campaigns.config import CAMPAIGNS, Campaign, Plan, validate
from simulation.campaigns.evidence import inspect_package, read_object
from simulation.campaigns.manager import CampaignResult, Progress, run_campaign
from simulation.configuration.profiles import list_engine_profiles
from simulation.paths import data_root
from simulation.plants.factory import create_engine_plant, plant_selection_for
from simulation.plants.types import PlantModelKind
from simulation.tools.analysis import Recording, load_recording
from simulation.verification.baseline import fadec_control_requirements_baseline
from simulation.verification.test_cases import fadec_test_case_catalog
from simulation.verification.trace import build_trace


class WorkbenchModel:
    """One local worker for synchronous campaign services. UI polls on its own thread."""

    def __init__(self, root: Path | None = None, campaign: Campaign | None = None):
        self.root = root if root is not None else data_root() / "campaigns"
        self.campaign = replace(campaign or CAMPAIGNS["smoke"], output=str(self.root))
        self.directory: Path | None = None
        self.summary: dict | None = None
        self.run_index = 0
        self.pinned: Recording | None = None
        self.record: Recording | None = None
        self.progress: Progress | None = None
        self.completed: list[Progress] = []
        self._pool = ThreadPoolExecutor(max_workers=1)
        self._future: Future[CampaignResult] | None = None
        self._queue: SimpleQueue[Progress] = SimpleQueue()
        self._cancel = Event()
        self._prepare()

    def _prepare(self) -> None:
        self.plan: Plan = validate(self.campaign)
        self.trace = build_trace(
            self.plan.executions,
            self.campaign.engine_profile,
            PlantModelKind(self.campaign.plant),
            self.plan.tests,
        )

    def packages(self) -> list[Path]:
        return sorted(
            (p.parent for p in self.root.glob("*/checksums.json")), reverse=True
        )

    @property
    def busy(self) -> bool:
        return self._future is not None

    @property
    def status(self) -> str:
        if self.busy:
            return "CANCELLING" if self._cancel.is_set() else "RUNNING"
        return self.summary["verdict"] if self.summary else "NOT_RUN"

    def _clear(self) -> None:
        self.summary = None
        self.directory = None
        self.run_index = 0
        self.record = None
        self.progress = None
        self.completed.clear()

    def configure(self, campaign: Campaign) -> None:
        if self.busy:
            raise RuntimeError("Cancel or finish the active campaign first")
        new = replace(campaign, output=str(self.root))
        validate(new)
        self.campaign = new
        self._clear()
        self._prepare()

    def cycle(self, field: str) -> None:
        c = self.campaign
        if field == "campaign":
            names = list(CAMPAIGNS)
            index = names.index(c.campaign_id) if c.campaign_id in names else -1
            self.configure(CAMPAIGNS[names[(index + 1) % len(names)]])
        elif field == "profile":
            profiles = [p.profile_id for p in list_engine_profiles()]
            next_index = (profiles.index(c.engine_profile) + 1) % len(profiles)
            self.configure(
                replace(
                    c,
                    engine_profile=profiles[next_index],
                    software_configuration="profile",
                )
            )
        elif field == "plant":
            # Both engine definitions use PathSim.
            return
        else:
            raise ValueError(f"Unknown control {field}")

    def select_test(self, test_id: str) -> None:
        self.select_tests((test_id,))

    def select_tests(self, test_ids: tuple[str, ...], name: str = "") -> None:
        """Resolve the requested IDs as a single plan via the campaign validator."""
        if not test_ids:
            raise ValueError("Select at least one test case")
        catalog = fadec_test_case_catalog()
        cases = [catalog.test_case(key) for key in test_ids]
        single = len(cases) == 1
        key = name.strip() or (test_ids[0] if single else "custom")
        if key in CAMPAIGNS:
            raise ValueError("Choose a campaign ID different from a built-in preset")
        self.configure(
            replace(
                self.campaign,
                campaign_id=key,
                description=cases[0].title
                if single
                else f"Custom selection of {len(cases)} tests",
                scenario_groups=(),
                test_cases=test_ids,
            )
        )

    def requirement_catalogue(self) -> tuple[dict, list[dict]]:
        """Join statements to outcomes using the package's own baseline when loaded."""
        baseline = (
            read_object(self.directory / "baseline.json")
            if self.directory
            else fadec_control_requirements_baseline().to_dict()
        )
        definitions = {d["requirement_id"]: d for d in baseline["requirements"]}
        rows = []
        for outcome in self.trace["requirements"]:
            definition = definitions[outcome["requirement"]]
            row = {
                **definition,
                **outcome,
                "test": ", ".join(outcome["tests"]),
                "scope": "Yes" if outcome["selected"] else "—",
            }
            row["_search"] = " ".join(str(value) for value in row.values())
            rows.append(row)
        return baseline, rows

    @staticmethod
    def historical_requirements() -> list[dict]:
        """Read the project's original EMR statements without assigning outcomes."""
        source = (
            Path(__file__).resolve().parents[2]
            / "docs/requirements/engine_model_requirements.md"
        )
        parts = re.split(
            r"^(EMR-\d{3}):\s*", source.read_text(encoding="utf-8"), flags=re.M
        )
        return [
            dict(
                requirement=key,
                title=" ".join(body.replace("-\n", "-").split()),
                historical=True,
            )
            for key, body in zip(parts[1::2], parts[2::2], strict=True)
        ]

    def model_information(self) -> dict:
        if self.directory:
            return read_object(self.directory / "manifest.json")
        profile = self.plan.profile
        plant = create_engine_plant(
            plant_selection_for(
                self.campaign.plant,
                base=profile.engine_definition.plant,
            )
        )
        return dict(
            plant=plant.get_metadata(),
            engine_definition=profile.engine_definition.to_dict(),
            software_configuration=profile.fadec_calibration.to_dict(),
            profile_fidelity=profile.fidelity.value,
            compatibility_issues=[
                asdict(issue) for issue in profile.compatibility_issues
            ],
        )

    def _execute(self, campaign: Campaign) -> CampaignResult:
        result = run_campaign(campaign, cancel=self._cancel, progress=self._queue.put)
        return CampaignResult(result.directory, inspect_package(result.directory))

    def start(self) -> None:
        if self.busy:
            raise RuntimeError("Campaign already active")
        self._clear()
        self._prepare()
        self._cancel.clear()
        self._future = self._pool.submit(self._execute, self.campaign)

    def cancel(self) -> None:
        self._cancel.set()

    def poll(self) -> bool:
        """Consume worker messages on the presentation thread."""
        changed = False
        while True:
            try:
                self.progress = self._queue.get_nowait()
            except Empty:
                break
            if self.progress.run.execution != "RUNNING":
                self.completed.append(self.progress)
            changed = True
        if self._future and self._future.done():
            future, self._future = self._future, None
            result = future.result()
            self.accept_package(result.directory, result.summary)
            return True
        return changed

    def open(self, directory: Path) -> None:
        if self.busy:
            raise RuntimeError("A campaign is active")
        self.accept_package(directory, inspect_package(directory))

    def accept_package(self, directory: Path, summary: dict) -> None:
        """Install an already verified result on the presentation thread."""
        if self.busy:
            raise RuntimeError("A campaign is active")
        self._clear()
        self.directory = directory
        self.summary = summary
        self.trace = summary
        self.run_index = next(
            (
                i
                for i, run in enumerate(summary["runs"])
                if run["verdict"] in ("FAIL", "ERROR", "INCOMPLETE")
            ),
            0,
        )

    @property
    def run(self) -> dict:
        if not self.summary:
            raise ValueError("Run a campaign or load a package first")
        return self.summary["runs"][self.run_index]

    def change_run(self, delta: int) -> None:
        if not self.summary:
            raise ValueError("No recorded campaign")
        self.run_index = (self.run_index + delta) % len(self.summary["runs"])
        self.record = None

    def run_directory(self) -> Path:
        if not self.directory or not self.run["directory"]:
            raise ValueError("No recording for this execution")
        path = (self.directory / self.run["directory"]).resolve()
        if not path.is_relative_to(self.directory.resolve()):
            raise ValueError("Invalid run directory")
        return path

    def recording(self) -> Recording:
        if not self.record:
            self.record = load_recording(self.run_directory())
        return self.record

    def comparison(self) -> list[Recording]:
        current = self.recording()
        if self.pinned and current.directory != self.pinned.directory:
            return [self.pinned, current]
        return [current]

    def close(self) -> None:
        self.cancel()
        self._pool.shutdown(wait=False)
