"""Typed requirement and aggregate scenario verification results."""

import math
from dataclasses import dataclass, fields, replace
from enum import Enum
from pathlib import Path

from simulation.operation.engine_state import EngineOperatingState
from simulation.scenarios.actions import ActionResult
from simulation.verification.timing import TimingEvidence
from simulation.verification.evidence import RequirementEvidence
from simulation.verification.requirements import (
    EvaluationContext,
    EvaluationOutcome,
    Requirement,
    RequirementCategory,
    RequirementCriticality,
    RequirementStatus,
)


class ScenarioOverallStatus(Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    ERROR = "ERROR"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    INCOMPLETE = "INCOMPLETE"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True)
class RequirementResult:
    """Serializable identity, status, and evidence for one requirement."""

    requirement_id: str
    description: str
    category: RequirementCategory
    criticality: RequirementCriticality
    status: RequirementStatus
    evidence: RequirementEvidence
    message: str
    diagnostic_code: str | None = None


@dataclass(frozen=True)
class ScenarioResult:
    """Complete immutable result returned to CLI or future dashboards."""

    scenario_id: str
    scenario_name: str
    overall_status: ScenarioOverallStatus
    execution_status: str
    simulation_start_time_s: float
    simulation_end_time_s: float
    simulated_duration_s: float
    scheduler_preset: str
    scheduler_base_tick_s: float
    scheduler_execution_convention: str
    scheduler_task_configuration: tuple[
        tuple[str, int, int, int, bool],
        ...,
    ]
    plant_model_id: str
    plant_display_name: str
    plant_model_version: str
    wall_clock_execution_duration_s: float
    real_time_factor: float | None
    final_engine_state: EngineOperatingState
    action_results: tuple[ActionResult, ...]
    requirement_results: tuple[RequirementResult, ...]
    passed_requirement_count: int
    failed_requirement_count: int
    not_evaluated_requirement_count: int
    critical_failure_count: int
    run_directory: Path | None
    metadata_path: Path | None
    telemetry_path: Path | None
    event_path: Path | None
    requirements_path: Path | None
    scenario_path: Path | None
    report_path: Path | None
    summary: str
    exception_details: str | None = None
    timing: TimingEvidence | None = None
    numerical_guards: tuple[tuple[str, float], ...] = ()
    saturations: tuple[tuple[str, float], ...] = ()
    evidence_gap: str | None = None
    snapshot_count: int = 0


def evaluate_requirements(
    requirements: tuple[Requirement, ...],
    context: EvaluationContext,
) -> tuple[RequirementResult, ...]:
    """Evaluate every requirement and preserve evaluator errors explicitly."""

    results: list[RequirementResult] = []
    for requirement in requirements:
        try:
            outcome = _evaluate(requirement, context)
        except Exception as error:  # evaluator failures are verification evidence
            results.append(
                RequirementResult(
                    requirement_id=requirement.requirement_id,
                    description=requirement.description,
                    category=requirement.category,
                    criticality=requirement.criticality,
                    status=RequirementStatus.ERROR,
                    evidence=RequirementEvidence(
                        diagnostic_message=str(error),
                    ),
                    message=f"Evaluator error: {error}",
                    diagnostic_code="EVALUATOR_ERROR",
                )
            )
            continue
        results.append(
            RequirementResult(
                requirement_id=requirement.requirement_id,
                description=requirement.description,
                category=requirement.category,
                criticality=requirement.criticality,
                status=outcome.status,
                evidence=outcome.evidence,
                message=outcome.message,
                diagnostic_code=outcome.diagnostic_code,
            )
        )
    return tuple(results)


def _evaluate(
    requirement: Requirement, context: EvaluationContext
) -> EvaluationOutcome:
    if context.execution_status == "CANCELLED":
        return EvaluationOutcome(
            RequirementStatus.CANCELLED, RequirementEvidence(), "Execution cancelled"
        )
    if not context.snapshots:
        return EvaluationOutcome(
            RequirementStatus.NOT_EVALUATED,
            RequirementEvidence(),
            "No snapshots captured",
        )
    model = context.snapshots[0].plant_model_id
    if (
        model in {p.value for p in requirement.excluded_plants}
        or context.engine_profile_id in requirement.excluded_profiles
    ):
        if not requirement.applicability or not requirement.applicability.strip():
            raise ValueError("Missing controlled exclusion rationale")
        return EvaluationOutcome(
            RequirementStatus.NOT_APPLICABLE,
            RequirementEvidence(
                measured_value=f"{context.engine_profile_id}/{model}",
                diagnostic_message=requirement.applicability,
            ),
            requirement.applicability,
            "CONFIGURATION_EXCLUDED",
        )
    outcome = requirement.evaluator.evaluate(context)
    if (
        not isinstance(outcome, EvaluationOutcome)
        or not isinstance(outcome.status, RequirementStatus)
        or not isinstance(outcome.evidence, RequirementEvidence)
    ):
        raise TypeError("Invalid evaluator outcome")
    if outcome.status in (
        RequirementStatus.NOT_APPLICABLE,
        RequirementStatus.CANCELLED,
    ):
        raise ValueError("Evaluator cannot exclude a configuration or cancel execution")
    if outcome.status != RequirementStatus.PASS:
        return outcome
    evidence = outcome.evidence
    gap = context.evidence_gap
    if context.execution_status != "COMPLETED":
        gap = f"Execution {context.execution_status}"
    elif context.numerical_guards or context.snapshots[-1].numerical_guards:
        gap = "Numerical plant guard activated"
    elif (
        evidence.measured_value is None
        or (
            isinstance(evidence.measured_value, str)
            and not evidence.measured_value.strip()
        )
        or any(
            isinstance(value, float) and not math.isfinite(value)
            for value in (getattr(evidence, f.name) for f in fields(evidence))
        )
    ):
        gap = "Missing or non-finite measurement"
    if gap:
        return EvaluationOutcome(
            RequirementStatus.NOT_EVALUATED,
            replace(evidence, diagnostic_message=gap),
            gap,
            "INSUFFICIENT_EVIDENCE",
        )
    return outcome


def warning_only(requirement: Requirement) -> bool:
    return (
        requirement.criticality is RequirementCriticality.INFO
        and requirement.info_failure_is_warning_only
    )


def requirement_failure_impacts_scenario(
    requirement: Requirement, result: RequirementResult
) -> bool:
    """Compatibility predicate for checks blocking successful verification."""
    if result.status is RequirementStatus.NOT_APPLICABLE:
        return not (
            result.diagnostic_code == "CONFIGURATION_EXCLUDED"
            and requirement.applicability
            and requirement.applicability.strip()
            and result.message == requirement.applicability
            and (requirement.excluded_profiles or requirement.excluded_plants)
        )
    if result.status in (RequirementStatus.ERROR, RequirementStatus.CANCELLED):
        return True
    return result.status != RequirementStatus.PASS and not warning_only(requirement)


def verification_verdict(
    requirements: tuple[Requirement, ...], results: tuple[RequirementResult, ...]
) -> ScenarioOverallStatus:
    """Aggregate a completed execution. Empty or missing checks cannot pass."""
    by_id = {r.requirement_id: r for r in results}
    expected = {r.requirement_id for r in requirements}
    if len(by_id) != len(results) or by_id.keys() - expected:
        return ScenarioOverallStatus.ERROR
    missing = not requirements or bool(expected - by_id.keys())
    failed = cancelled = False
    for requirement in requirements:
        result = by_id.get(requirement.requirement_id)
        if result is None or not requirement_failure_impacts_scenario(
            requirement, result
        ):
            continue
        if result.status in (RequirementStatus.ERROR, RequirementStatus.NOT_APPLICABLE):
            return ScenarioOverallStatus.ERROR
        failed |= result.status is RequirementStatus.FAIL
        cancelled |= result.status is RequirementStatus.CANCELLED
        missing |= result.status is RequirementStatus.NOT_EVALUATED
    if failed:
        return ScenarioOverallStatus.FAIL
    if cancelled:
        return ScenarioOverallStatus.CANCELLED
    if missing:
        return ScenarioOverallStatus.INCOMPLETE
    if all(r.status is RequirementStatus.NOT_APPLICABLE for r in results):
        return ScenarioOverallStatus.NOT_APPLICABLE
    return ScenarioOverallStatus.PASS
