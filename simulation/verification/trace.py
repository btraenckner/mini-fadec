"""Join controlled plans to exact scenario and evaluator observations."""

from collections import Counter
from dataclasses import dataclass
from typing import Iterable

from simulation.plants.types import PlantModelKind
from simulation.scenarios.definitions import Scenario
from simulation.scenarios.library import list_all_scenarios
from simulation.verification.baseline import (
    BaselineRequirement,
    fadec_control_requirements_baseline,
)
from simulation.verification.results import RequirementResult
from simulation.verification.suitability import capability
from simulation.verification.test_cases import (
    TestCaseImplementationStatus,
    TestCaseSpecification,
    fadec_test_case_catalog,
)


@dataclass(frozen=True)
class Observation:
    """One planned execution, including executions which never started."""

    execution_id: str
    scenario_id: str
    seed: int
    repetition: int
    scheduler: str
    execution: str = "NOT_RUN"
    verdict: str = "NOT_RUN"
    directory: str = ""
    results: tuple[RequirementResult, ...] = ()
    diagnostic: str = ""


def aggregate(statuses: Iterable[str]) -> str:
    """Roll up an evidence set without counting exclusions as successful tests."""
    values = set(statuses)
    if not values or values == {"NOT_RUN"}:
        return "NOT_RUN"
    for status in ("ERROR", "FAIL", "CANCELLED"):
        if status in values:
            return status
    if values == {"NOT_APPLICABLE"}:
        return "NOT_APPLICABLE"
    if values <= {"PASS", "NOT_APPLICABLE"}:
        return "PASS"
    return "INCOMPLETE"


def exclusion(case: TestCaseSpecification, profile: str, plant: PlantModelKind) -> str:
    if profile in case.applicable_profile_ids and plant in case.applicable_plant_models:
        return ""
    if not case.applicability_notes.strip():
        raise ValueError(f"{case.test_case_id} lacks exclusion rationale")
    return f"{profile}/{plant.value} outside {case.test_case_id}. {case.applicability_notes}"


def evaluator_links(
    requirement: BaselineRequirement, scenarios: dict[str, Scenario]
) -> dict[str, tuple[str, ...]]:
    """Restrict the baseline's two lists to the real, bidirectional edges."""
    links = {}
    for sid in requirement.scenario_ids:
        available = {r.requirement_id for r in scenarios[sid].requirements}
        matches = tuple(
            rid for rid in requirement.executable_requirement_ids if rid in available
        )
        if not matches:
            raise ValueError(f"{sid} lacks evaluator for {requirement.requirement_id}")
        links[sid] = matches
    if {r for ids in links.values() for r in ids} != set(
        requirement.executable_requirement_ids
    ):
        raise ValueError(f"Unresolved evaluator in {requirement.requirement_id}")
    return links


def _evidence_verdict(run: Observation, result: RequirementResult | None) -> str:
    if run.execution in ("NOT_RUN", "CANCELLED"):
        return run.execution
    if run.verdict == "ERROR":
        return "ERROR"
    if result and result.status.value in ("FAIL", "ERROR"):
        return result.status.value
    if run.execution != "COMPLETED" or not run.directory or not result:
        return "NOT_EVALUATED"
    if result.status.value == "PASS" and result.evidence.measured_value is None:
        return "NOT_EVALUATED"
    # Only the catalogue can exclude a formal objective.
    if result.status.value == "NOT_APPLICABLE":
        return "ERROR"
    return result.status.value


def build_trace(
    observations: tuple[Observation, ...],
    profile: str,
    plant: PlantModelKind,
    selected_tests: tuple[str, ...],
) -> dict:
    baseline = fadec_control_requirements_baseline()
    catalog = fadec_test_case_catalog()
    library = {s.scenario_id: s for s in list_all_scenarios()}
    if len({r.execution_id for r in observations}) != len(observations):
        raise ValueError("Duplicate execution IDs")
    rows = []
    summaries = []
    for req in baseline.requirements:
        edges = evaluator_links(req, library)
        cases = catalog.for_requirement(req.requirement_id)
        if set(req.planned_test_case_ids) != {case.test_case_id for case in cases}:
            raise ValueError(f"Test trace mismatch for {req.requirement_id}")
        statuses = []
        gaps = []
        for case in cases:
            if set(case.scenario_ids) != set(edges):
                raise ValueError(f"Scenario trace mismatch for {case.test_case_id}")
            excluded = exclusion(case, profile, plant)
            model = capability(case, plant)
            gap = excluded or model.gap
            if (
                case.implementation_status
                != TestCaseImplementationStatus.EXECUTABLE_SCENARIO
            ):
                gap = gap or case.implementation_status.value
            observed_seeds = {
                r.seed for r in observations if r.scenario_id in case.scenario_ids
            }
            if (
                observed_seeds
                and not {e.random_seed for e in case.environments} <= observed_seeds
            ):
                gap = gap or "Catalogue reference seed missing. Sensitivity runs only."
            if gap:
                gaps.append(gap)
            for sid in case.scenario_ids or ("",):
                runs = [r for r in observations if r.scenario_id == sid]
                for run in runs or [Observation("", sid, 0, 0, "")]:
                    actual = {r.requirement_id: r for r in run.results}
                    for eid in edges.get(sid, ("",)):
                        result = actual.get(eid)
                        status = _evidence_verdict(run, result)
                        if excluded:
                            status = "NOT_APPLICABLE"
                        elif gap and status == "PASS":
                            status = "INCOMPLETE"
                        statuses.append(status)
                        evidence = result.evidence if result else None
                        rows.append(
                            dict(
                                requirement=req.requirement_id,
                                criticality=req.criticality.value,
                                method=req.verification_method.value,
                                test=case.test_case_id,
                                level=case.verification_level.value,
                                implementation=case.implementation_status.value,
                                scenario=sid,
                                profile=profile,
                                plant=plant.value,
                                capability=model.objective,
                                scope=model.scope,
                                execution_id=run.execution_id,
                                configuration=f"{run.directory}/metadata.json"
                                if run.directory
                                else "",
                                scheduler=run.scheduler,
                                seed=run.seed if run.execution_id else "",
                                repetition=run.repetition or "",
                                execution=run.execution,
                                evaluator=eid,
                                evidence=f"{run.directory}/requirements.json"
                                if run.directory
                                else "",
                                measured=evidence.measured_value if evidence else None,
                                acceptance=req.acceptance_criteria,
                                lower=evidence.lower_limit if evidence else None,
                                upper=evidence.upper_limit if evidence else None,
                                tolerance=evidence.tolerance if evidence else None,
                                margin=evidence.margin if evidence else None,
                                evaluator_status=result.status.value
                                if result
                                else "NOT_RUN",
                                evidence_status=status,
                                message=result.message if result else run.diagnostic,
                                gap=gap,
                            )
                        )
        verdict = aggregate(statuses)
        summaries.append(
            dict(
                requirement=req.requirement_id,
                title=req.title,
                criticality=req.criticality.value,
                method=req.verification_method.value,
                tests=req.planned_test_case_ids,
                selected=any(tc in selected_tests for tc in req.planned_test_case_ids),
                implemented=all(
                    c.implementation_status
                    == TestCaseImplementationStatus.EXECUTABLE_SCENARIO
                    for c in cases
                ),
                executed=any(
                    r.scenario_id in edges and bool(r.directory) for r in observations
                ),
                verdict=verdict,
                gap=" ".join(gaps)
                or (
                    "Missing or incomplete execution/evaluator evidence"
                    if verdict in ("NOT_RUN", "INCOMPLETE")
                    else ""
                ),
            )
        )
    verdicts = {s["requirement"]: s["verdict"] for s in summaries}
    for row in rows:
        row["requirement_verdict"] = verdicts[row["requirement"]]
    tests = [
        dict(
            test=c.test_case_id,
            selected=c.test_case_id in selected_tests,
            title=c.title,
            verdict=aggregate(verdicts[r] for r in c.linked_requirement_ids),
        )
        for c in catalog.test_cases
    ]
    return dict(
        requirements=summaries,
        tests=tests,
        matrix=rows,
        coverage=dict(
            planned=len(summaries),
            implemented=sum(s["implemented"] for s in summaries),
            executed=sum(s["executed"] for s in summaries),
            verdicts=dict(Counter(verdicts.values())),
        ),
    )
