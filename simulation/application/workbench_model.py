"""Presentation state for browsing a plan and immutable recorded evidence."""

from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event

from simulation.campaigns.config import CAMPAIGNS, Campaign, Plan, validate
from simulation.campaigns.evidence import inspect_package, read_object
from simulation.campaigns.manager import CampaignResult, Progress, run_campaign
from simulation.configuration.profiles import get_engine_profile, list_engine_profiles
from simulation.plants.factory import create_engine_plant, plant_selection_for
from simulation.plants.types import PlantModelKind
from simulation.tools.analysis import Recording, load_recording
from simulation.verification.trace import build_trace


class WorkbenchModel:
    """One local worker for synchronous campaign services. UI polls on its own thread."""

    def __init__(
        self, root: Path = Path("artifacts/campaigns"), campaign: Campaign | None = None
    ):
        self.root = root
        self.campaign = replace(campaign or CAMPAIGNS["smoke"], output=str(root))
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
        elif field == "plant":
            other = next(m.value for m in PlantModelKind if m.value != c.plant)
            self.configure(replace(c, plant=other))
        elif field == "profile":
            profiles = [p.profile_id for p in list_engine_profiles()]
            index = (profiles.index(c.engine_profile) + 1) % len(profiles)
            self.configure(
                replace(
                    c, engine_profile=profiles[index], software_configuration="profile"
                )
            )
        else:
            raise ValueError(f"Unknown control {field}")

    def select_test(self, test_id: str) -> None:
        case = next(t for t in self.trace["tests"] if t["test"] == test_id)
        self.configure(
            replace(
                self.campaign,
                campaign_id=test_id,
                description=case["title"],
                scenario_groups=(),
                test_cases=(test_id,),
            )
        )

    def model_information(self) -> dict:
        if self.directory:
            return read_object(self.directory / "manifest.json")
        profile = get_engine_profile(self.campaign.engine_profile)
        plant = create_engine_plant(
            plant_selection_for(
                self.campaign.plant,
                base=profile.engine_definition.plant,
            )
        )
        return dict(
            plant=plant.get_metadata(),
            software_configuration=profile.fadec_calibration.to_dict(),
            profile_fidelity=profile.fidelity.value,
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
