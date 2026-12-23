"""Campaign orchestration. Only ScenarioRunner drives the scheduler."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from threading import Event

from simulation.campaigns.config import Campaign, Plan, validate
from simulation.campaigns.evidence import (
    SCHEMA,
    digest,
    finish_package,
    prepare_package,
    read_object,
    verify_recording,
)
from simulation.plants.types import PlantModelKind
from simulation.scenarios.runner import ScenarioRunner
from simulation.scenarios.serialization import (
    definition_to_dict,
    normalize_deterministic_result,
)
from simulation.verification.results import ScenarioResult
from simulation.verification.trace import Observation, aggregate, build_trace


@dataclass(frozen=True)
class Progress:
    directory: Path
    index: int
    total: int
    run: Observation
    time_s: float
    maximum_s: float


@dataclass(frozen=True)
class CampaignResult:
    directory: Path
    summary: dict

    @property
    def exit_code(self) -> int:
        return {"PASS": 0, "FAIL": 1, "ERROR": 2, "CANCELLED": 130}.get(
            self.summary["verdict"], 3
        )


def _observe(
    run: Observation,
    result: ScenarioResult,
    directory: Path,
    references: dict,
    plan: Plan,
) -> Observation:
    actual = replace(
        run,
        execution=result.execution_status,
        verdict=result.overall_status.value,
        directory=result.run_directory.relative_to(directory).as_posix()
        if result.run_directory
        else "",
        results=result.requirement_results,
        diagnostic=result.exception_details or result.evidence_gap or "",
    )
    if result.run_directory is None or actual.verdict == "ERROR":
        return replace(actual, verdict="ERROR")
    try:
        verify_recording(result.run_directory, result.snapshot_count)
        metadata = read_object(result.run_directory / "metadata.json")
        report = read_object(result.run_directory / "requirements.json")
        if (
            report.get("requirement_results")
            != definition_to_dict(result.requirement_results)
            or report.get("action_results") != definition_to_dict(result.action_results)
            or report.get("overall_result") != actual.verdict
            or report.get("execution_status") != actual.execution
            or report.get("scenario_id") != run.scenario_id
            or result.scenario_id != run.scenario_id
            or metadata["plant_model_id"] != plan.campaign.plant
            or metadata["configuration_summary"]["engine_profile_id"]
            != plan.campaign.engine_profile
            or metadata["engine_definition"] != plan.profile.engine_definition.to_dict()
            or metadata["fadec_calibration"] != plan.profile.fadec_calibration.to_dict()
            or result.scheduler_preset != run.scheduler
            or metadata["sensor_random_seed"] != run.seed
            or metadata["overall_verification_result"] != actual.verdict
        ):
            raise ValueError("Execution differs from plan or persisted verdict")
        if actual.execution == "COMPLETED":
            key = run.scenario_id, run.seed
            normalized = (
                normalize_deterministic_result(result),
                *(
                    digest(result.run_directory / name)
                    for name in ("telemetry.csv", "events.csv", "snapshots.csv")
                ),
            )
            if references.setdefault(key, normalized) != normalized:
                raise ValueError("Deterministic repetition mismatch")
    except (ValueError, KeyError, OSError) as exc:
        return replace(actual, verdict="ERROR", diagnostic=str(exc))
    return actual


def _summarize(plan: Plan, runs: tuple[Observation, ...]) -> dict:
    c = plan.campaign
    trace = build_trace(runs, c.engine_profile, PlantModelKind(c.plant), plan.tests)
    execution = "COMPLETED"
    if any(r.execution == "CANCELLED" for r in runs):
        execution = "CANCELLED"
    elif any(r.execution != "COMPLETED" for r in runs):
        execution = "INCOMPLETE"
    verdict = aggregate(
        [
            *(r.verdict for r in runs),
            *(t["verdict"] for t in trace["tests"] if t["selected"]),
        ]
    )
    if execution == "CANCELLED" and verdict not in ("ERROR", "FAIL"):
        verdict = "CANCELLED"
    if execution != "COMPLETED" and verdict == "PASS":
        verdict = "INCOMPLETE"
    return {
        "schema_version": SCHEMA,
        "campaign_id": c.campaign_id,
        "description": c.description,
        "plant": c.plant,
        "engine_profile": c.engine_profile,
        "software_configuration": c.software_configuration,
        "compatibility_issues": [
            issue.code for issue in plan.profile.compatibility_issues
        ],
        "execution": execution,
        "verdict": verdict,
        "ended_utc": datetime.now(timezone.utc).isoformat(),
        "runs": definition_to_dict(runs),
        **trace,
    }


def run_campaign(
    campaign: Campaign,
    *,
    cancel: Event | None = None,
    progress: Callable[[Progress], None] | None = None,
) -> CampaignResult:
    plan = validate(campaign)
    directory = prepare_package(plan)
    scenarios = {s.scenario_id: s for s in plan.scenarios}
    cancel = cancel or Event()
    runs = list(plan.executions)
    references = {}
    for index, run in enumerate(runs):
        scenario = scenarios[run.scenario_id]
        settings = dict(scenario.configuration_overrides)
        settings.update(
            artifact_base_directory=str(directory / "runs" / run.execution_id),
            sensor_random_seed=run.seed,
        )
        scenario = replace(
            scenario,
            random_seed=run.seed,
            configuration_overrides=tuple(settings.items()),
        )
        runner = ScenarioRunner(engine_profile=plan.campaign.engine_profile)

        def notify_progress(observation: Observation, time_s: float) -> None:
            if progress:
                progress(
                    Progress(
                        directory,
                        index + 1,
                        len(runs),
                        observation,
                        time_s,
                        scenario.max_duration_s,
                    )
                )

        if cancel.is_set():
            runs[index] = replace(
                run,
                execution="CANCELLED",
                verdict="CANCELLED",
                diagnostic="Cancelled before execution",
            )
            break
        try:
            state = runner.prepare_scenario(scenario)
            running = replace(run, execution="RUNNING")
            notify_progress(running, 0)
            tick = 0
            while runner.result is None:
                if cancel.is_set():
                    runner.cancel_scenario()
                    break
                state = runner.step_scenario()
                tick += 1
                if tick % 500 == 0:
                    notify_progress(running, state.current_simulation_time_s)
            assert runner.result is not None
            runs[index] = _observe(run, runner.result, directory, references, plan)
        except Exception as error:
            runs[index] = replace(
                run,
                execution="ERROR",
                verdict="ERROR",
                diagnostic=f"{type(error).__name__}: {error}",
            )
        notify_progress(
            runs[index], runner.result.simulated_duration_s if runner.result else 0
        )
        if cancel.is_set() and runs[index].execution == "CANCELLED":
            break
    summary = _summarize(plan, tuple(runs))
    finish_package(directory, summary)
    return CampaignResult(directory, summary)
