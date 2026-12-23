"""Explicit construction and discovery of supported engine plants."""

from dataclasses import replace

from simulation.core.types import AmbientConditions
from simulation.plants.config import PlantSelectionConfig
from simulation.plants.interfaces import EnginePlant
from simulation.plants.types import (
    PlantModelDescriptor,
    PlantModelKind,
)


_PLANT_MODELS = (
    PlantModelDescriptor(
        model=PlantModelKind.PATHSIM_GREYBOX_V1,
        display_name="PathSim nonlinear grey-box v1",
    ),
)


def list_plant_models() -> tuple[PlantModelDescriptor, ...]:
    """Return supported plants in stable display order."""

    return _PLANT_MODELS


def plant_selection_for(
    model: PlantModelKind | str,
    *,
    base: PlantSelectionConfig | None = None,
) -> PlantSelectionConfig:
    """Return an independent selection for one stable model identifier."""

    model_kind = _normalize_model(model)
    return replace(base or PlantSelectionConfig(), model=model_kind)


def create_engine_plant(
    selection_config: PlantSelectionConfig | PlantModelKind | str | None = None,
    *,
    initial_ambient: AmbientConditions | None = None,
) -> EnginePlant:
    """Create exactly the requested backend without fallback behavior."""

    if selection_config is None:
        config = PlantSelectionConfig()
    elif isinstance(selection_config, PlantSelectionConfig):
        config = selection_config
    else:
        config = plant_selection_for(selection_config)

    from simulation.plants.pathsim_greybox.model import PathSimGreyBoxEngineModel

    return PathSimGreyBoxEngineModel(
        configuration=config.pathsim,
        initial_ambient=initial_ambient,
    )


def _normalize_model(model: PlantModelKind | str) -> PlantModelKind:
    if isinstance(model, PlantModelKind):
        return model
    try:
        return PlantModelKind(model.strip().lower())
    except (AttributeError, ValueError) as error:
        raise ValueError(f"unknown plant model: {model}") from error
