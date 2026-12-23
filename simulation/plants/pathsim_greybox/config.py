"""Validated immutable configuration for the PathSim grey-box plant."""

import math
from dataclasses import dataclass, field


def _require_finite(name: str, value: float) -> None:
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")


def _require_positive(name: str, value: float) -> None:
    _require_finite(name, value)
    if value <= 0.0:
        raise ValueError(f"{name} must be greater than zero")


@dataclass(frozen=True)
class PathSimSolverConfig:
    """Deterministic fixed-step solver settings for PathSim 0.24."""

    solver_id: str = "rk4"
    fixed_step: bool = True
    internal_step_s: float | None = None
    internal_substep_count: int = 1
    absolute_tolerance: float | None = None
    relative_tolerance: float | None = None

    def __post_init__(self) -> None:
        if self.solver_id != "rk4":
            raise ValueError("PathSim plant supports only the rk4 solver")
        if not self.fixed_step:
            raise ValueError("PathSim plant requires fixed-step integration")
        if self.internal_step_s is not None:
            _require_positive("internal_step_s", self.internal_step_s)
        if (
            isinstance(self.internal_substep_count, bool)
            or not isinstance(self.internal_substep_count, int)
            or self.internal_substep_count <= 0
        ):
            raise ValueError("internal_substep_count must be a positive integer")
        for name, value in (
            ("absolute_tolerance", self.absolute_tolerance),
            ("relative_tolerance", self.relative_tolerance),
        ):
            if value is not None:
                _require_positive(name, value)


@dataclass(frozen=True)
class PathSimInitialConditions:
    """Initial continuous states for one plant instance."""

    effective_fuel: float = 0.0
    normalized_speed: float = 0.0
    gas_temperature_c: float | None = None

    def __post_init__(self) -> None:
        _require_finite("initial effective_fuel", self.effective_fuel)
        _require_finite("initial normalized_speed", self.normalized_speed)
        if not 0.0 <= self.effective_fuel <= 1.0:
            raise ValueError("initial effective_fuel must be between zero and one")
        if self.normalized_speed < 0.0:
            raise ValueError("initial normalized_speed must be non-negative")
        if self.gas_temperature_c is not None:
            _require_finite(
                "initial gas_temperature_c",
                self.gas_temperature_c,
            )


@dataclass(frozen=True)
class PathSimGreyBoxConfig:
    """Engine-specific ISA anchors and normalized dynamics, defaulting to P1000-PRO."""

    fuel_time_constant_s: float = 0.15
    normalized_inertia: float = 1.5
    starter_torque_gain_per_s: float = 0.19
    turbine_torque_gain_per_s: float = 1.0
    # Fitted jointly to zero net torque at published idle and full fuel flow.
    compressor_load_gain_per_s: float = 0.9113903107632964
    friction_load_gain_per_s: float = 0.09038188302143771
    friction_knee_speed_ratio: float = 0.02
    minimum_lightoff_speed_ratio: float = 0.075
    full_combustion_speed_ratio: float = 0.26
    ignition_effectiveness: float = 0.95
    combustion_base_temperature_rise_c: float = 453.0
    linear_fuel_temperature_gain_c: float = 218.0
    quadratic_fuel_temperature_gain_c: float = 74.0
    maximum_combustion_temperature_rise_c: float = 765.0
    speed_temperature_cooling_gain_c: float = 90.0
    thermal_time_constant_s: float = 0.7
    idle_speed_rpm: float = 19_000.0
    maximum_speed_rpm: float = 61_500.0
    maximum_normalized_speed: float = 1.10
    idle_thrust_n: float = 45.0
    maximum_thrust_n: float = 1_100.0
    # Approximate intermediate x-coordinates for each tenth of usable
    # thrust, read from the blue RPM curve on page 9 of JetCat's 2021 sheet.
    intermediate_speeds_rpm: tuple[float, ...] = (
        30_600.0,
        37_000.0,
        41_800.0,
        45_600.0,
        48_900.0,
        51_800.0,
        54_400.0,
        56_800.0,
        59_000.0,
    )
    idle_fuel_flow_ml_min: float = 550.0
    maximum_fuel_flow_ml_min: float = 3_200.0
    minimum_gas_temperature_c: float = -80.0
    initial_conditions: PathSimInitialConditions = field(
        default_factory=PathSimInitialConditions
    )
    solver: PathSimSolverConfig = field(default_factory=PathSimSolverConfig)

    def __post_init__(self) -> None:
        positive_values = (
            ("fuel_time_constant_s", self.fuel_time_constant_s),
            ("normalized_inertia", self.normalized_inertia),
            ("thermal_time_constant_s", self.thermal_time_constant_s),
            (
                "maximum_combustion_temperature_rise_c",
                self.maximum_combustion_temperature_rise_c,
            ),
            ("maximum_speed_rpm", self.maximum_speed_rpm),
            ("maximum_normalized_speed", self.maximum_normalized_speed),
            ("friction_knee_speed_ratio", self.friction_knee_speed_ratio),
            ("idle_speed_rpm", self.idle_speed_rpm),
        )
        for name, value in positive_values:
            _require_positive(name, value)
        knots = (
            self.idle_speed_rpm,
            *self.intermediate_speeds_rpm,
            self.maximum_speed_rpm,
        )
        if any(not a < b for a, b in zip(knots, knots[1:])):
            raise ValueError(
                "thrust map speeds must increase strictly from idle to maximum"
            )
        if not 0.0 < self.idle_thrust_n < self.maximum_thrust_n:
            raise ValueError("thrust anchors must increase from idle to maximum")
        if not 0.0 < self.idle_fuel_flow_ml_min < self.maximum_fuel_flow_ml_min:
            raise ValueError("fuel flow anchors must increase from idle to maximum")
        finite_values = (
            ("starter_torque_gain_per_s", self.starter_torque_gain_per_s),
            ("turbine_torque_gain_per_s", self.turbine_torque_gain_per_s),
            ("compressor_load_gain_per_s", self.compressor_load_gain_per_s),
            ("friction_load_gain_per_s", self.friction_load_gain_per_s),
            ("ignition_effectiveness", self.ignition_effectiveness),
            (
                "combustion_base_temperature_rise_c",
                self.combustion_base_temperature_rise_c,
            ),
            (
                "linear_fuel_temperature_gain_c",
                self.linear_fuel_temperature_gain_c,
            ),
            (
                "quadratic_fuel_temperature_gain_c",
                self.quadratic_fuel_temperature_gain_c,
            ),
            (
                "speed_temperature_cooling_gain_c",
                self.speed_temperature_cooling_gain_c,
            ),
            ("maximum_thrust_n", self.maximum_thrust_n),
            ("maximum_fuel_flow_ml_min", self.maximum_fuel_flow_ml_min),
            ("minimum_gas_temperature_c", self.minimum_gas_temperature_c),
        )
        for name, value in finite_values:
            _require_finite(name, value)
        if any(value < 0.0 for _, value in finite_values[:-1]):
            raise ValueError("gain and maximum parameters must be non-negative")
        if not (
            0.0
            <= self.minimum_lightoff_speed_ratio
            < self.full_combustion_speed_ratio
            <= self.maximum_normalized_speed
        ):
            raise ValueError("combustion speed ratios must be strictly ordered")
        if not 0.0 <= self.ignition_effectiveness <= 1.0:
            raise ValueError("ignition_effectiveness must be between zero and one")
        if (
            self.initial_conditions.normalized_speed
            > self.maximum_normalized_speed
        ):
            raise ValueError(
                "initial normalized_speed exceeds maximum_normalized_speed"
            )
        if (
            self.initial_conditions.gas_temperature_c is not None
            and self.initial_conditions.gas_temperature_c
            < self.minimum_gas_temperature_c
        ):
            raise ValueError(
                "initial gas_temperature_c is below minimum_gas_temperature_c"
            )
