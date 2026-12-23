"""Smaller JetCat plant for a fixed-controller SIL comparison."""

from simulation.configuration.engine_definition import (
    EngineDataProvenance,
    EngineDefinition,
    EngineHardwareSpecification,
    EngineOperatingEnvelope,
    EngineSourceReference,
)
from simulation.configuration.jetcat_p1000_pro import (
    p1000_pro_calibration,
    p1000_pro_sensors,
)
from simulation.configuration.profile_types import (
    EngineConfigurationProfile,
    EngineProfileFidelity,
)
from simulation.plants.config import PlantSelectionConfig
from simulation.plants.pathsim_greybox.config import PathSimGreyBoxConfig


JETCAT_P550_PRO_PROFILE_ID = "jetcat-p550-pro"
JETCAT_P550_PRO_ENGINE_ID = "jetcat-p550-pro-public-greybox"


def _plant() -> PlantSelectionConfig:
    idle, maximum = 26_000.0, 83_000.0
    idle_flow, maximum_flow = 300.0, 1_650.0
    # Solve c*x^2 + f*x/(x+k) = flow/max_flow at both steady points.
    # Preserve the baseline normalized drive, drag knee and unmeasured lags.
    x = idle / maximum
    k = PathSimGreyBoxConfig.friction_knee_speed_ratio
    friction = (idle_flow / maximum_flow - x**2) / (x / (x + k) - x**2 / (1 + k))
    compressor = 1.0 - friction / (1 + k)
    # Equal thrust increments on a cubic RPM curve through the two anchors.
    knots = tuple(
        (idle**3 + (maximum**3 - idle**3) * i / 10) ** (1 / 3) for i in range(1, 10)
    )
    return PlantSelectionConfig(
        pathsim=PathSimGreyBoxConfig(
            idle_speed_rpm=idle,
            maximum_speed_rpm=maximum,
            idle_thrust_n=28.0,
            maximum_thrust_n=550.0,
            idle_fuel_flow_ml_min=idle_flow,
            maximum_fuel_flow_ml_min=maximum_flow,
            intermediate_speeds_rpm=knots,
            friction_load_gain_per_s=friction,
            compressor_load_gain_per_s=compressor,
        )
    )


def jetcat_p550_pro_definition() -> EngineDefinition:
    """Provide the P550 operating envelope independently of the FADEC schedule."""

    return EngineDefinition(
        engine_id=JETCAT_P550_PRO_ENGINE_ID,
        display_name="JetCat P550-PRO",
        definition_version="1.0.0",
        hardware=EngineHardwareSpecification(
            manufacturer="Ingenieurbüro CAT, M. Zipperer GmbH",
            model_name="JetCat P550-PRO",
            engine_type="single-spool turbojet",
            idle_speed_rpm=26_000.0,
            maximum_speed_rpm=83_000.0,
            idle_thrust_n=28.0,
            maximum_thrust_n=550.0,
            idle_fuel_flow_ml_min=300.0,
            maximum_fuel_flow_ml_min=1_650.0,
            minimum_exhaust_temperature_c=480.0,
            maximum_exhaust_temperature_c=750.0,
            mass_kg=4.9,
            diameter_mm=175.0,
            mass_flow_kg_s=0.93,
            specific_fuel_consumption_kg_n_h=0.144,
        ),
        provenance=EngineDataProvenance(
            data_quality="Manufacturer ISA endpoints with assumed grey-box dynamics",
            sources=(
                EngineSourceReference(
                    title="JetCat P550-PRO engines",
                    url="https://www.jetcat.de/jetcat/anleitungen/P550-PRO-Datasheet.pdf",
                    revision="V1.1, 2023-02",
                    data_scope="ISA speed, thrust, fuel, EGT, flow, SFC, mass and diameter.",
                ),
            ),
            modelling_assumptions=(
                "Idle and maximum fuel flows set two steady spool load coefficients.",
                "Intermediate thrust uses a cubic speed interpolation between ISA endpoints.",
                "Use the same normalized inertia, starter, combustion, thermal and lag assumptions as P1000.",
                "Use the same sensors, protection thresholds and P1000 calibration for the comparison.",
            ),
            known_limitations=(
                "Deliberately mismatched SIL experiment. The controller targets P1000-PRO.",
                "The shared 70,000 rpm measurement range cannot cover P550 maximum speed.",
                "No measured P550 transient data or JetCat ECU calibration.",
            ),
        ),
        plant=_plant(),
        sensors=p1000_pro_sensors(),
        operating_envelope=EngineOperatingEnvelope(
            idle_speed_rpm=26_000.0,
            maximum_continuous_speed_rpm=83_000.0,
            maximum_transient_speed_rpm=83_000.0,
        ),
    )


def jetcat_p550_pro_profile() -> EngineConfigurationProfile:
    """Keep the original controller target, calibration and sensor interface."""

    return EngineConfigurationProfile(
        profile_id=JETCAT_P550_PRO_PROFILE_ID,
        display_name="JetCat P550-PRO",
        fidelity=EngineProfileFidelity.PUBLIC_DATA_GREY_BOX,
        engine_definition=jetcat_p550_pro_definition(),
        fadec_calibration=p1000_pro_calibration(),
    )
