"""Engineering units of comparable numeric columns in the flat CSV schema."""

SIGNAL_UNITS = {
    **dict.fromkeys(
        (
            "rotor_speed_rpm",
            "measured_rotor_speed_rpm",
            "validated_rotor_speed_rpm",
            "speed_setpoint_rpm",
            "speed_error_rpm",
            "rotor_speed_measurement_error_rpm",
        ),
        "rpm",
    ),
    **dict.fromkeys(
        (
            "exhaust_temperature_c",
            "measured_exhaust_temperature_c",
            "validated_exhaust_temperature_c",
            "exhaust_temperature_measurement_error_c",
            "plant_gas_temperature_c",
            "plant_equilibrium_temperature_c",
            "egt_intervention_temperature_c",
            "egt_maximum_temperature_c",
            "ambient_temperature_c",
        ),
        "°C",
    ),
    **dict.fromkeys(
        (
            "throttle_demand",
            "throttle_command",
            "allowed_fuel_command",
            "requested_fuel_command",
            "acceleration_fuel_limit",
            "egt_fuel_limit",
            "overspeed_fuel_limit",
            "speed_ratio",
            "deceleration_minimum_fuel_command",
            "state_maximum_fuel_command",
            "plant_normalized_speed",
            "plant_effective_fuel",
            "plant_combustion_effectiveness",
        ),
        "normalized",
    ),
    "ambient_pressure_pa": "Pa",
    "estimated_thrust_n": "N",
    "estimated_fuel_flow_ml_min": "ml/min",
    "rotor_acceleration_rpm_per_s": "rpm/s",
    "rotor_deceleration_rpm_per_s": "rpm/s",
    "state_duration_s": "s",
    "start_elapsed_s": "s",
    "plant_time_s": "s",
    "scheduler_missed_release_count": "releases",
}


def signal_label(name: str) -> str:
    if name in ("rotor_speed_rpm", "exhaust_temperature_c") or name.startswith(
        "plant_"
    ):
        role = "Plant truth"
    elif name.startswith("measured_"):
        role = "Raw sensor"
    elif name.startswith("validated_"):
        role = "Validated"
    elif (
        "limit" in name
        or "maximum" in name
        or "intervention" in name
        or "setpoint" in name
    ):
        role = "Limit / target"
    elif name.startswith("estimated"):
        role = "Estimate"
    else:
        role = "Simulation"
    title = (
        name.removeprefix("validated_").removeprefix("measured_").removeprefix("plant_")
    )
    for suffix in ("_rpm_per_s", "_ml_min", "_rpm", "_c", "_n", "_pa", "_s"):
        if title.endswith(suffix):
            title = title.removesuffix(suffix)
            break
    return f"{role} · {title.replace('_', ' ')} [{SIGNAL_UNITS[name]}]"
