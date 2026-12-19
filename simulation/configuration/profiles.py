"""JetCat P1000-PRO is the sole supported SIL configuration."""

from simulation.configuration.jetcat_p1000_pro import (
    JETCAT_P1000_PRO_PROFILE_ID,
    jetcat_p1000_pro_profile,
)
from simulation.configuration.profile_types import EngineConfigurationProfile


def list_engine_profiles() -> tuple[EngineConfigurationProfile, ...]:
    return (jetcat_p1000_pro_profile(),)


def get_engine_profile(profile_id: str) -> EngineConfigurationProfile:
    """Return one fresh profile by stable identifier."""

    normalized_id = profile_id.strip().lower()
    for profile in list_engine_profiles():
        if profile.profile_id == normalized_id:
            return profile
    available = ", ".join(
        profile.profile_id for profile in list_engine_profiles()
    )
    raise KeyError(
        f"unknown engine profile {profile_id!r}; available: {available}"
    )


__all__ = (
    "JETCAT_P1000_PRO_PROFILE_ID",
    "get_engine_profile",
    "jetcat_p1000_pro_profile",
    "list_engine_profiles",
)
