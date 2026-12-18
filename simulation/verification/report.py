"""Machine-readable and concise Markdown scenario verification reports."""

import csv
from collections import Counter
from collections.abc import Sequence
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from simulation.scenarios.definitions import Scenario
from simulation.scenarios.serialization import scenario_to_dict
from simulation.scenarios.library import list_all_scenarios
from simulation.verification.trace import evaluator_links
from simulation.telemetry.serialization import TELEMETRY_FIELDS, snapshot_to_telemetry_row
from simulation.telemetry.snapshot import SimulationSnapshot
from simulation.verification.baseline import (
    RequirementBaseline,
    fadec_control_requirements_baseline,
)
from simulation.verification.requirements import RequirementStatus
from simulation.verification.results import ScenarioResult
from simulation.verification.serialization import (
    REQUIREMENTS_REPORT_SCHEMA_VERSION,
    update_json_object,
    write_json_exclusive,
)
from simulation.verification.test_cases import (
    TestCaseCatalog,
    TestCaseSpecification,
    fadec_test_case_catalog,
)


def write_snapshots(directory: Path, snapshots: Sequence[SimulationSnapshot]) -> None:
    """Preserve the exact sample stream used for evaluation, including dropouts."""
    with (directory / "snapshots.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=TELEMETRY_FIELDS)
        writer.writeheader()
        writer.writerows(snapshot_to_telemetry_row(s) for s in snapshots)


def write_verification_artifacts(
    scenario: Scenario,
    result: ScenarioResult,
    run_directory: Path,
    *,
    generated_at: datetime | None = None,
    git_commit: str | None = None,
) -> tuple[Path, Path, Path]:
    """Write scenario JSON, requirements JSON, and Markdown exactly once."""

    with TemporaryDirectory(dir=run_directory, prefix=".verification-") as temp:
        staging = Path(temp)
        paths = _stage_reports(
            scenario, result, run_directory, staging, generated_at, git_commit
        )
        # Publish only fully written files. A link fails if an artifact already
        # exists. Roll back only our own new links on a later publication error.
        with ExitStack() as rollback:
            for path in paths:
                path.hardlink_to(staging / path.name)
                rollback.callback(path.unlink, missing_ok=True)
            metadata = staging / "metadata.json"
            if metadata.exists():
                metadata.replace(run_directory / metadata.name)
            rollback.pop_all()
        return paths


def _stage_reports(
    scenario: Scenario,
    result: ScenarioResult,
    run_directory: Path,
    staging: Path,
    generated_at: datetime | None,
    git_commit: str | None,
) -> tuple[Path, Path, Path]:
    generated = generated_at or datetime.now(timezone.utc)
    scenario_path = run_directory / "scenario.json"
    requirements_path = run_directory / "requirements.json"
    report_path = run_directory / "report.md"
    requirements_baseline = fadec_control_requirements_baseline()
    test_case_catalog = fadec_test_case_catalog()
    linked_test_cases = _validated_test_case_trace(
        scenario,
        requirements_baseline,
        test_case_catalog,
    )
    test_case_ids = tuple(
        test_case.test_case_id for test_case in linked_test_cases
    )
    baseline_requirement_ids = (
        test_case_catalog.requirement_ids_for_scenario(scenario.scenario_id)
    )

    write_json_exclusive(staging / scenario_path.name, scenario_to_dict(scenario))
    _write_markdown_report(
        path=staging / report_path.name,
        scenario=scenario,
        result=result,
        git_commit=git_commit,
        requirements_baseline=requirements_baseline,
        test_case_catalog=test_case_catalog,
        test_case_ids=test_case_ids,
        baseline_requirement_ids=baseline_requirement_ids,
    )
    metadata = run_directory / "metadata.json"
    if metadata.exists() or result.overall_status.value == "PASS":
        staged_metadata = staging / metadata.name
        copyfile(metadata, staged_metadata)
        update_json_object(
            staged_metadata,
            {
                "scenario_id": scenario.scenario_id,
                "scenario_name": scenario.name,
                "scenario_tags": scenario.tags,
                "scenario_execution_status": result.execution_status,
                "overall_verification_result": result.overall_status.value,
                "numerical_guards": result.numerical_guards,
                "saturations": result.saturations,
                "verification_snapshot_count": result.snapshot_count,
                "evidence_gap": result.evidence_gap,
                "requirements_baseline_id": requirements_baseline.baseline_id,
                "requirements_baseline_version": requirements_baseline.version,
                "requirements_baseline_status": (
                    requirements_baseline.status.value
                ),
                "test_case_catalog_id": test_case_catalog.catalog_id,
                "test_case_catalog_version": test_case_catalog.version,
                "test_case_catalog_status": test_case_catalog.status.value,
                "formal_test_case_ids": test_case_ids,
                "baseline_requirement_ids": baseline_requirement_ids,
                "requirement_counts": {
                    "passed": result.passed_requirement_count,
                    "failed": result.failed_requirement_count,
                    "not_evaluated": result.not_evaluated_requirement_count,
                    "critical_failures": result.critical_failure_count,
                },
                "action_counts": {
                    "total": len(result.action_results),
                    "executed": sum(
                        action.status.value == "EXECUTED"
                        for action in result.action_results
                    ),
                    "failed": sum(
                        action.status.value in {"FAILED", "TIMED_OUT"}
                        for action in result.action_results
                    ),
                },
            },
        )
    write_json_exclusive(
        staging / requirements_path.name,
        {
            "report_schema_version": REQUIREMENTS_REPORT_SCHEMA_VERSION,
            "requirements_baseline": {
                "baseline_id": requirements_baseline.baseline_id,
                "version": requirements_baseline.version,
                "status": requirements_baseline.status.value,
            },
            "test_case_catalog": {
                "catalog_id": test_case_catalog.catalog_id,
                "version": test_case_catalog.version,
                "status": test_case_catalog.status.value,
            },
            "traceability": {
                "test_case_ids": test_case_ids,
                "baseline_requirement_ids": baseline_requirement_ids,
            },
            "scenario_id": result.scenario_id,
            "scenario_name": result.scenario_name,
            "overall_result": result.overall_status.value,
            "execution_status": result.execution_status,
            "diagnostic": result.exception_details,
            "evidence_gap": result.evidence_gap,
            "snapshot_count": result.snapshot_count,
            "timing_audit": result.timing,
            "numerical_guards": result.numerical_guards,
            "saturations": result.saturations,
            "status_counts": dict(Counter(r.status.value for r in result.requirement_results)),
            "plant": {
                "model_id": result.plant_model_id,
                "display_name": result.plant_display_name,
                "model_version": result.plant_model_version,
            },
            "scheduler": {
                "preset": result.scheduler_preset,
                "base_tick_s": result.scheduler_base_tick_s,
                "execution_convention": (
                    result.scheduler_execution_convention
                ),
                "tasks": result.scheduler_task_configuration,
            },
            "summary_counts": {
                "passed": result.passed_requirement_count,
                "failed": result.failed_requirement_count,
                "not_evaluated": result.not_evaluated_requirement_count,
                "critical_failures": result.critical_failure_count,
            },
            "requirement_results": result.requirement_results,
            "action_results": result.action_results,
            "generated_at": generated.isoformat(),
            "paths": {
                "run_directory": result.run_directory,
                "metadata": result.metadata_path,
                "telemetry": result.telemetry_path,
                "snapshots": run_directory / "snapshots.csv",
                "events": result.event_path,
                "scenario": scenario_path,
                "requirements": requirements_path,
                "report": report_path,
            },
        },
    )
    return scenario_path, requirements_path, report_path


def _write_markdown_report(
    *,
    path: Path,
    scenario: Scenario,
    result: ScenarioResult,
    git_commit: str | None,
    requirements_baseline: RequirementBaseline,
    test_case_catalog: TestCaseCatalog,
    test_case_ids: tuple[str, ...],
    baseline_requirement_ids: tuple[str, ...],
) -> None:
    failed = tuple(
        requirement
        for requirement in result.requirement_results
        if requirement.status in {RequirementStatus.FAIL, RequirementStatus.ERROR}
    )
    lines = [
        f"# Verification Report: {scenario.scenario_id}",
        "",
        f"**Scenario:** {scenario.name}",
        "",
        scenario.description,
        "",
        f"**Scenario result:** {result.overall_status.value}",
        "",
        f"- Execution status: {result.execution_status}",
        f"- Evidence gap: {result.evidence_gap or 'none'}",
        f"- Numerical guards: {result.numerical_guards or 'none'}",
        f"- Saturations: {result.saturations or 'none'}",
        f"- Evaluated snapshots: {result.snapshot_count}",
        f"- Simulated duration: {result.simulated_duration_s:.3f} s",
        f"- Scheduler preset: {result.scheduler_preset}",
        (
            "- Plant model: "
            f"{result.plant_display_name} ({result.plant_model_id}, "
            f"version {result.plant_model_version})"
        ),
        f"- Scheduler base tick: {result.scheduler_base_tick_s:.6f} s",
        (
            "- Scheduler execution convention: "
            f"{result.scheduler_execution_convention}"
        ),
        f"- Wall-clock duration: {result.wall_clock_execution_duration_s:.6f} s",
        f"- Final engine state: {result.final_engine_state.value}",
        (
            "- Requirements baseline: "
            f"{requirements_baseline.baseline_id} "
            f"v{requirements_baseline.version} "
            f"({requirements_baseline.status.value})"
        ),
        (
            "- Test-case catalog: "
            f"{test_case_catalog.catalog_id} "
            f"v{test_case_catalog.version} "
            f"({test_case_catalog.status.value})"
        ),
        f"- Formal test cases: {_format_ids(test_case_ids)}",
        f"- Baseline requirements: {_format_ids(baseline_requirement_ids)}",
        f"- Git commit: {git_commit or 'unavailable'}",
        f"- Run directory: {result.run_directory or 'unavailable'}",
        "",
        "## Summary",
        "",
        f"- Passed: {result.passed_requirement_count}",
        f"- Failed: {result.failed_requirement_count}",
        f"- Not evaluated: {result.not_evaluated_requirement_count}",
        f"- Critical failures: {result.critical_failure_count}",
        "",
        "## Scheduler Tasks",
        "",
        "| Task | Period (ticks) | Phase (ticks) | Priority | Enabled |",
        "|---|---:|---:|---:|---:|",
    ]
    lines.extend(
        f"| {name} | {period} | {phase} | {priority} | {enabled} |"
        for name, period, phase, priority, enabled
        in result.scheduler_task_configuration
    )
    lines.extend(
        [
        "",
        "## Actions",
        "",
        "| Action | Status | Time (s) | Message |",
        "|---|---:|---:|---|",
        ]
    )
    lines.extend(
        f"| {action.action_id} | {action.status.value} | "
        f"{_format_optional(action.execution_time_s)} | "
        f"{_escape_table(action.message)} |"
        for action in result.action_results
    )
    lines.extend(
        [
            "",
            "## Requirements",
            "",
            "| Requirement | Criticality | Status | Evidence |",
            "|---|---:|---:|---|",
        ]
    )
    lines.extend(
        f"| {requirement.requirement_id} | {requirement.criticality.value} | "
        f"{requirement.status.value} | {_escape_table(requirement.message)} |"
        for requirement in result.requirement_results
    )
    if failed:
        strict_upper = {
            req.requirement_id for req in scenario.requirements
            if getattr(req.evaluator, "strict", False)
        }
        lines.extend(["", "## Failed Requirement Details", ""])
        for requirement in failed:
            evidence = requirement.evidence
            limit = _format_limit(
                evidence.lower_limit, evidence.upper_limit,
                strict_upper=requirement.requirement_id in strict_upper,
            )
            lines.extend(
                [
                    f"### {requirement.requirement_id}",
                    "",
                    requirement.description,
                    "",
                    f"- Status: {requirement.status.value}",
                    f"- Message: {requirement.message}",
                    f"- Measured: {evidence.measured_value}",
                    f"- Expected: {evidence.expected_value}",
                    f"- Limit: {limit}",
                    f"- Tolerance: {evidence.tolerance}",
                    f"- Margin: {evidence.margin}",
                    f"- First violation: {evidence.first_violation_time_s}",
                    f"- Diagnostic: {evidence.diagnostic_message or requirement.diagnostic_code}",
                    "",
                ]
            )
    if result.exception_details:
        lines.extend(
            [
                "## Execution Error",
                "",
                result.exception_details,
                "",
            ]
        )
    lines.extend(
        [
            "",
            "## Run Artifacts",
            "",
            "- [Verification samples](snapshots.csv)",
            f"- [Telemetry]({Path('telemetry.csv')})",
            f"- [Events]({Path('events.csv')})",
            f"- [Metadata]({Path('metadata.json')})",
            f"- [Scenario definition]({Path('scenario.json')})",
            f"- [Requirement results]({Path('requirements.json')})",
            "",
            "This report is produced by a development simulation environment, "
            "not a certified aerospace verification tool.",
        ]
    )
    with path.open("x", encoding="utf-8") as report_file:
        report_file.write("\n".join(lines))
        report_file.write("\n")


def _format_optional(value: float | None) -> str:
    return "-" if value is None else f"{value:.3f}"


def _format_limit(
    lower: float | None, upper: float | None, *, strict_upper: bool = False
) -> str:
    limits = []
    if lower is not None:
        limits.append(f">= {lower}")
    if upper is not None:
        operator = "<" if strict_upper else "<="
        limits.append(f"{operator} {upper}")
    return " and ".join(limits) or "-"


def _escape_table(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


def _format_ids(values: tuple[str, ...]) -> str:
    return ", ".join(values) if values else "none linked"


def _validated_test_case_trace(
    scenario: Scenario,
    requirements_baseline: RequirementBaseline,
    test_case_catalog: TestCaseCatalog,
) -> tuple[TestCaseSpecification, ...]:
    linked_test_cases = test_case_catalog.for_scenario(scenario.scenario_id)
    scenario_requirement_ids = {
        requirement.requirement_id for requirement in scenario.requirements
    }
    definitions = {s.scenario_id: s for s in list_all_scenarios()}
    for test_case in linked_test_cases:
        for requirement_id in test_case.linked_requirement_ids:
            requirement = requirements_baseline.requirement(requirement_id)
            if scenario.scenario_id not in requirement.scenario_ids:
                raise ValueError(
                    f"test case {test_case.test_case_id} links scenario "
                    f"{scenario.scenario_id} outside baseline requirement "
                    f"{requirement_id}"
                )
            required_ids = evaluator_links(requirement, definitions)[scenario.scenario_id]
            if not scenario_requirement_ids.issuperset(required_ids):
                raise ValueError(
                    f"scenario {scenario.scenario_id} does not contain executable "
                    f"evidence for baseline requirement {requirement_id}"
                )
    return linked_test_cases
