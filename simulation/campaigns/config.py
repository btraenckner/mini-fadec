"""Strict, reproducible selection from the existing controlled catalogues."""

import json
import math
import re
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path

from simulation.configuration.compatibility import validate_sil_configuration
from simulation.configuration.profile_types import EngineConfigurationProfile
from simulation.configuration.profiles import (
    JETCAT_P1000_PRO_PROFILE_ID,
    get_engine_profile,
)
from simulation.paths import data_root
from simulation.plants.factory import plant_selection_for
from simulation.plants.types import PlantModelKind
from simulation.scenarios.definitions import Scenario
from simulation.scenarios.library import (
    list_all_scenarios,
    list_environment_scenarios,
    list_pathsim_scenarios,
    list_scenarios,
)
from simulation.scheduling.presets import get_scheduler_preset
from simulation.verification.baseline import fadec_control_requirements_baseline
from simulation.verification.test_cases import (
    TEST_CASE_CATALOG_VERSION,
    fadec_test_case_catalog,
)
from simulation.verification.trace import Observation, build_trace, exclusion


@dataclass(frozen=True)
class Campaign:
    campaign_id: str
    description: str
    baseline_version: str
    catalog_version: str
    schema_version: str = "1.0"
    test_cases: tuple[str, ...] = ()
    scenario_groups: tuple[str, ...] = ()
    engine_profile: str = JETCAT_P1000_PRO_PROFILE_ID
    plant: str = PlantModelKind.PATHSIM_GREYBOX_V1.value
    software_configuration: str = "profile"
    scheduler_preset: str = "scenario"
    initial_state: str = "OFF"
    ambient_temperature_c: float | None = None
    ambient_pressure_pa: float | None = None
    seeds: tuple[int, ...] = (0,)
    repetitions: int = 1
    output: str = field(default_factory=lambda: str(data_root() / "campaigns"))

    @classmethod
    def from_dict(cls, data: dict) -> "Campaign":
        if not isinstance(data, dict):
            raise ValueError("Campaign must be a JSON object")
        unknown = set(data) - {f.name for f in fields(cls)}
        if unknown or "schema_version" not in data:
            raise ValueError(
                f"Missing schema_version or unknown fields {sorted(unknown)}"
            )
        payload = data.copy()
        for key in ("test_cases", "scenario_groups", "seeds"):
            if key in data:
                if not isinstance(data[key], list):
                    raise ValueError(f"{key} must be an array")
                payload[key] = tuple(data[key])
        try:
            return cls(**payload)
        except TypeError as error:
            raise ValueError(f"Invalid campaign fields. {error}") from error


def _builtin(name: str, description: str, **kwargs) -> Campaign:
    return Campaign(name, description, "0.1.0", TEST_CASE_CATALOG_VERSION, **kwargs)


CAMPAIGNS = {
    c.campaign_id: c
    for c in (
        _builtin(
            "smoke",
            "Hot-start cutoff and hung-start timeout",
            test_cases=("TC-START-001", "TC-START-002"),
        ),
        _builtin(
            "standard",
            "JetCat PathSim SIL regression with fixed P1000-PRO FADEC",
            scenario_groups=("regression",),
        ),
        _builtin(
            "engine-response",
            "Throttle schedule and 70% step with fixed P1000-PRO FADEC",
            test_cases=("TC-SPD-001", "TC-SPD-002"),
        ),
        _builtin(
            "pathsim",
            "Development plant checks",
            scenario_groups=("pathsim",),
            plant="pathsim_greybox_v1",
        ),
        _builtin(
            "ambient", "Partial SIL environment challenge", test_cases=("TC-ENV-001",)
        ),
        _builtin(
            "latency",
            "Experimental slow-sensor sensitivity",
            scenario_groups=("slow-sensors",),
        ),
    )
}


def _unique_keys(items: list[tuple[str, object]]) -> dict:
    data = dict(items)
    if len(data) != len(items):
        raise ValueError("Duplicate JSON fields")
    return data


def load_campaign(name: str) -> Campaign:
    # Old command lines still run the integrated regression. Only one
    # standard preset should appear in the workbench and CLI catalogue.
    if name == "system-pathsim":
        return CAMPAIGNS["standard"]
    if name in CAMPAIGNS:
        return CAMPAIGNS[name]
    return Campaign.from_dict(
        json.loads(
            Path(name).read_text(encoding="utf-8"), object_pairs_hook=_unique_keys
        )
    )


def groups() -> dict[str, tuple[str, ...]]:
    return {
        "regression": tuple(s.scenario_id for s in list_scenarios()),
        "environment": tuple(s.scenario_id for s in list_environment_scenarios()),
        "pathsim": tuple(s.scenario_id for s in list_pathsim_scenarios()),
        "slow-controller": ("SCN-SCHED-005",),
        "slow-sensors": ("SCN-SCHED-006",),
    }


@dataclass(frozen=True)
class Plan:
    campaign: Campaign
    tests: tuple[str, ...]
    scenarios: tuple[Scenario, ...]
    executions: tuple[Observation, ...]
    profile: EngineConfigurationProfile


def _check_fields(c: Campaign) -> None:
    for key, value in asdict(c).items():
        if key in ("test_cases", "scenario_groups", "seeds"):
            kind = int if key == "seeds" else str
            if (
                not isinstance(value, tuple)
                or any(type(v) is not kind for v in value)
                or len(value) != len(set(value))
            ):
                raise ValueError(f"Invalid or duplicate entries in {key}")
        elif key == "repetitions":
            if type(value) is not int or value < 1:
                raise ValueError("repetitions must be a positive integer")
        elif key.startswith("ambient_"):
            if value is not None and (
                type(value) not in (int, float) or not math.isfinite(value)
            ):
                raise ValueError(f"Invalid {key}")
        elif not isinstance(value, str) or not value.strip() or "\0" in value:
            raise ValueError(f"Invalid {key}")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", c.campaign_id):
        raise ValueError("Invalid campaign identifier")
    if c.schema_version != "1.0" or c.initial_state != "OFF":
        raise ValueError("Schema 1.0 supports catalogue cold OFF initial conditions")
    if not c.seeds or any(v < 0 for v in c.seeds):
        raise ValueError("Provide non-negative deterministic seeds")
    if (c.ambient_temperature_c is None) != (c.ambient_pressure_pa is None):
        raise ValueError("Supply both ambient inputs or use the catalogue defaults")
    if not c.test_cases and not c.scenario_groups:
        raise ValueError("Select tests or scenario groups")
    output = Path(c.output)
    if any(p.exists() and not p.is_dir() for p in (output, *output.parents)):
        raise ValueError("Output must be a directory")


def validate(c: Campaign) -> Plan:
    """Resolve the entire execution list before creating a runtime or evidence."""
    _check_fields(c)
    catalog = fadec_test_case_catalog()
    baseline = fadec_control_requirements_baseline()
    if (
        baseline.version != c.baseline_version
        or catalog.version != c.catalog_version
        or catalog.requirements_baseline_version != baseline.version
        or catalog.requirements_baseline_id != baseline.baseline_id
    ):
        raise ValueError("Baseline or catalogue version mismatch")
    profile = get_engine_profile(c.engine_profile)
    model = PlantModelKind(c.plant)
    definition = replace(
        profile.engine_definition,
        plant=plant_selection_for(model, base=profile.engine_definition.plant),
    )
    cal = profile.fadec_calibration
    validate_sil_configuration(definition, cal, profile_id=profile.profile_id)
    software = f"{cal.calibration_id}@{cal.calibration_version}"
    if c.software_configuration not in ("profile", software):
        raise ValueError(f"Software configuration must match {software}")
    c = replace(c, engine_profile=profile.profile_id, software_configuration=software)
    available = groups()
    selected = set()
    for name in c.scenario_groups:
        if name not in available:
            raise ValueError(f"Unknown group {name}")
        selected.update(available[name])
    for tid in c.test_cases:
        case = catalog.test_case(tid)
        if not case.scenario_ids:
            raise ValueError(f"No executable scenario for {tid}")
        selected.update(case.scenario_ids)
    tests = tuple(
        case.test_case_id
        for case in catalog.test_cases
        if case.scenario_ids and set(case.scenario_ids) <= selected
    )
    library = {s.scenario_id: s for s in list_all_scenarios()}
    if not selected or selected - library.keys():
        raise ValueError("Unresolved scenario selection")
    scenarios = []
    executions = []
    for sid, scenario in library.items():
        if sid not in selected:
            continue
        if (
            scenario.plant_config_override
            and scenario.plant_config_override.model != model
        ):
            raise ValueError(
                f"{sid} requires {scenario.plant_config_override.model.value}"
            )
        settings = dict(scenario.configuration_overrides)
        fixed = settings.get("scheduler_preset")
        preset = (
            c.scheduler_preset
            if c.scheduler_preset != "scenario"
            else (fixed or "nominal-multirate")
        )
        scheduler = get_scheduler_preset(preset)
        preset = scheduler.preset_name
        if (fixed and preset != fixed) or (
            not scheduler.mandatory_regression and "experimental" not in scenario.tags
        ):
            raise ValueError(f"Incompatible scheduler {preset} for {sid}")
        ambient = (
            settings.get("ambient_temperature_c", 15.0),
            settings.get("ambient_pressure_pa", 101325.0),
        )
        if (
            c.ambient_temperature_c is not None
            and (c.ambient_temperature_c, c.ambient_pressure_pa) != ambient
        ):
            raise ValueError(f"{sid} requires controlled ambient inputs {ambient}")
        for case in catalog.for_scenario(sid):
            reason = exclusion(case, c.engine_profile, model)
            if reason:
                raise ValueError(reason)
            if (
                case.initial_state.value != c.initial_state
                or scenario.max_duration_s > case.maximum_duration_s
            ):
                raise ValueError(
                    f"Initial state or duration conflicts with {case.test_case_id}"
                )
            if not any(
                (env.ambient_temperature_c, env.ambient_pressure_pa) == ambient
                for env in case.environments
            ):
                raise ValueError(f"{sid} outside catalogue environment")
        settings["scheduler_preset"] = preset
        scenarios.append(
            replace(
                scenario,
                configuration_overrides=tuple(settings.items()),
                plant_config_override=definition.plant,
            )
        )
        for seed in c.seeds:
            for repetition in range(1, c.repetitions + 1):
                executions.append(
                    Observation(
                        f"run-{len(executions) + 1:04d}",
                        sid,
                        seed,
                        repetition,
                        preset,
                    )
                )
    build_trace((), profile.profile_id, model, tests)
    return Plan(c, tests, tuple(scenarios), tuple(executions), profile)
