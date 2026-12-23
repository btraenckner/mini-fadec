from dataclasses import replace

import pytest

from simulation.campaigns.config import Campaign, CAMPAIGNS, validate, load_campaign
from simulation.configuration.profiles import list_engine_profiles
from simulation.plants.types import PlantModelKind


def test_standard_resolves_unique_cases_and_controlled_scheduler_pair():
    plan = validate(CAMPAIGNS["standard"])
    assert len(plan.tests) == 23
    assert len({x.scenario_id for x in plan.executions}) == len(plan.executions) == 18
    assert {x.scheduler for x in plan.executions} == {
        "nominal-multirate",
        "single-rate",
    }
    assert "TC-ENV-001" not in plan.tests


def test_previous_pathsim_campaign_name_resolves_to_the_single_standard_plan():
    assert "system-pathsim" not in CAMPAIGNS
    assert load_campaign("system-pathsim") == CAMPAIGNS["standard"]
    assert CAMPAIGNS["standard"].plant == "pathsim_greybox_v1"
    assert CAMPAIGNS["standard"].engine_profile == "jetcat-p1000-pro"


def test_registered_campaigns_and_explicit_matched_configurations():
    for campaign in CAMPAIGNS.values():
        assert validate(campaign).executions
    for profile in list_engine_profiles():
        for model in PlantModelKind:
            plan = validate(
                replace(
                    CAMPAIGNS["smoke"],
                    engine_profile=profile.profile_id,
                    plant=model.value,
                    seeds=(0, 27),
                    repetitions=2,
                )
            )
            assert len(plan.executions) == 8
            assert plan.campaign.software_configuration.startswith(
                profile.fadec_calibration.calibration_id
            )


@pytest.mark.parametrize(
    "changes",
    [
        {"schema_version": "2"},
        {"baseline_version": "stale"},
        {"catalog_version": "stale"},
        {"plant": "unknown"},
        {"engine_profile": "unknown"},
        {"software_configuration": "other"},
        {"repetitions": True},
        {"repetitions": 0},
        {"seeds": ()},
        {"seeds": (1, 1)},
        {"seeds": (False,)},
        {"initial_state": "RUNNING"},
        {"campaign_id": "../run"},
        {"plant": "first_order"},
        {"scenario_groups": ("missing",)},
        {"scheduler_preset": "slow-sensors"},
        {"scheduler_preset": "single-rate"},
        {"ambient_temperature_c": 25, "ambient_pressure_pa": 101325},
        {"test_cases": ("TC-UNKNOWN-001",)},
    ],
)
def test_bad_plan_cannot_start_execution(changes, tmp_path):
    with pytest.raises((ValueError, KeyError)):
        validate(replace(CAMPAIGNS["standard"], output=str(tmp_path), **changes))
    assert not list(tmp_path.iterdir())


def test_strict_json_configuration(tmp_path):
    path = tmp_path / "test.json"
    path.write_text('{"schema_version":"1.0", "schema_version":"old"}')
    with pytest.raises(ValueError, match="Duplicate"):
        load_campaign(str(path))
    with pytest.raises(ValueError, match="unknown fields"):
        Campaign.from_dict({"profile_typo": "bogus"})
