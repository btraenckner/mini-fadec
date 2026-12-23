"""Typed pairing of one engine definition with one FADEC calibration."""

from dataclasses import dataclass, field
from enum import Enum

from simulation.configuration.compatibility import (
    CompatibilityIssue,
    validate_sil_configuration,
)
from simulation.configuration.engine_definition import EngineDefinition
from simulation.configuration.fadec_calibration import FadecCalibration


class EngineProfileFidelity(Enum):
    """Evidence level behind a selectable engine profile."""

    PUBLIC_DATA_GREY_BOX = "public-data grey-box"


@dataclass(frozen=True)
class EngineConfigurationProfile:
    """A selectable SIL pair, including any declared comparison mismatches."""

    profile_id: str
    display_name: str
    fidelity: EngineProfileFidelity
    engine_definition: EngineDefinition
    fadec_calibration: FadecCalibration
    compatibility_issues: tuple[CompatibilityIssue, ...] = field(init=False)

    @property
    def selection_label(self) -> str:
        thrust = self.engine_definition.hardware.maximum_thrust_n
        return f"{self.display_name} · {thrust:,.0f} N" if thrust else self.display_name

    def __post_init__(self) -> None:
        if not self.profile_id.strip():
            raise ValueError("profile_id cannot be empty")
        if not self.display_name.strip():
            raise ValueError("display_name cannot be empty")
        issues = validate_sil_configuration(
            self.engine_definition,
            self.fadec_calibration,
            profile_id=self.profile_id,
        )
        object.__setattr__(self, "compatibility_issues", issues)
