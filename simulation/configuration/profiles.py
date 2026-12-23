"""Two JetCat plants, one fixed P1000-PRO SIL controller."""

from simulation.configuration.jetcat_p1000_pro import (
    JETCAT_P1000_PRO_PROFILE_ID,
    jetcat_p1000_pro_profile,
)
from simulation.configuration.jetcat_p550_pro import (
    JETCAT_P550_PRO_PROFILE_ID,
    jetcat_p550_pro_profile,
)
from simulation.configuration.profile_types import EngineConfigurationProfile

_PROFILES = {
    JETCAT_P1000_PRO_PROFILE_ID: jetcat_p1000_pro_profile,
    JETCAT_P550_PRO_PROFILE_ID: jetcat_p550_pro_profile,
}


def list_engine_profiles() -> tuple[EngineConfigurationProfile, ...]:
    return tuple(factory() for factory in _PROFILES.values())


def get_engine_profile(profile_id: str) -> EngineConfigurationProfile:
    """Return one fresh profile by stable identifier."""

    normalized_id = profile_id.strip().lower()
    if normalized_id in _PROFILES:
        return _PROFILES[normalized_id]()
    available = ", ".join(_PROFILES)
    raise KeyError(
        f"unknown engine profile {profile_id!r}; available: {available}"
    )


__all__ = (
    "JETCAT_P1000_PRO_PROFILE_ID",
    "JETCAT_P550_PRO_PROFILE_ID",
    "get_engine_profile",
    "jetcat_p1000_pro_profile",
    "jetcat_p550_pro_profile",
    "list_engine_profiles",
)
