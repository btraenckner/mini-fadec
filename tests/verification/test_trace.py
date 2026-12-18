"""Structural trace and runtime evidence must remain distinguishable."""

from dataclasses import replace

from simulation.configuration.profiles import REFERENCE_ENGINE_PROFILE_ID
from simulation.plants.types import PlantModelKind
from simulation.scenarios.library import get_scenario
from simulation.scenarios.runner import ScenarioRunner
from simulation.verification.trace import Observation, aggregate, build_trace, exclusion
from simulation.verification.test_cases import fadec_test_case_catalog


def trace(*runs):
    return build_trace(
        runs, REFERENCE_ENGINE_PROFILE_ID, PlantModelKind.FIRST_ORDER, ("TC-START-001",)
    )


def test_unexecuted_controlled_trace_and_model_gaps():
    result = trace()
    assert result["coverage"] == dict(
        planned=26, implemented=25, executed=0, verdicts={"NOT_RUN": 26}
    )
    assert all(row["capability"] and row["evaluator"] for row in result["matrix"])
    assert "ambient" in result["requirements"][-1]["gap"]
    assert aggregate(["PASS", "NOT_RUN"]) == "INCOMPLETE"
    assert aggregate(["PASS", "FAIL", "ERROR"]) == "ERROR"
    assert aggregate(["NOT_APPLICABLE"]) == "NOT_APPLICABLE"


def test_exclusion_uses_controlled_backend_and_rationale():
    case = fadec_test_case_catalog().test_cases[0]
    limited = replace(
        case,
        applicable_plant_models=(PlantModelKind.FIRST_ORDER,),
        applicability_notes="First-order reference only",
    )
    assert exclusion(
        limited, REFERENCE_ENGINE_PROFILE_ID, PlantModelKind.PATHSIM_GREYBOX_V1
    )
    assert not exclusion(
        limited, REFERENCE_ENGINE_PROFILE_ID, PlantModelKind.FIRST_ORDER
    )


def test_trace_needs_every_evaluator_and_repetition(tmp_path):
    scenario = replace(
        get_scenario("SCN-START-001"),
        configuration_overrides=(("artifact_base_directory", str(tmp_path)),),
    )
    result = ScenarioRunner().run_scenario(scenario)
    observation = Observation(
        "one",
        scenario.scenario_id,
        0,
        1,
        result.scheduler_preset,
        result.execution_status,
        result.overall_status.value,
        str(result.run_directory),
        result.requirement_results,
    )
    assert (
        trace(replace(observation, seed=2))["coverage"]["verdicts"]["INCOMPLETE"] == 1
    )
    assert trace(observation)["coverage"]["verdicts"] == {"PASS": 1, "NOT_RUN": 25}
    for missing in (
        replace(observation, execution_id="two", repetition=2, results=()),
        replace(observation, execution_id="two", repetition=2, directory=""),
        replace(observation, execution_id="two", repetition=2, execution="NOT_RUN"),
    ):
        assert trace(observation, missing)["coverage"]["verdicts"]["INCOMPLETE"] == 1
