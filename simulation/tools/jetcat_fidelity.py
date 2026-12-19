"""Reproduce the JetCat ISA step comparison without creating a run package."""

import argparse
import json
from dataclasses import asdict, dataclass
from statistics import fmean

from simulation.application.factory import create_application
from simulation.telemetry.snapshot import SimulationSnapshot


@dataclass(frozen=True)
class OperatingPoint:
    state: str
    rpm: float
    thrust_n: float
    fuel_ml_min: float
    egt_c: float


@dataclass(frozen=True)
class StepComparison:
    seed: int
    idle: OperatingPoint
    full: OperatingPoint
    return_to_idle: OperatingPoint
    acceleration_s: float | None
    deceleration_s: float | None
    peak_rpm: float
    peak_egt_c: float
    numerical_guards: tuple[str, ...]
    saturations: tuple[str, ...]


def _mean_point(samples: list[SimulationSnapshot]) -> OperatingPoint:
    """Average the last second of plant truth at a 10 ms observation period."""
    window = samples[-100:]
    return OperatingPoint(
        window[-1].operating_state.value,
        fmean(s.rotor_speed_rpm for s in window),
        fmean(s.estimated_thrust_n for s in window),
        fmean(s.estimated_fuel_flow_ml_min for s in window),
        fmean(s.exhaust_temperature_c for s in window),
    )


def measure_steps(seed: int = 0) -> StepComparison:
    """Measure first entry into 1% of the published 42,500 rpm span.

    JetCat gives nominal times without a crossing definition. This convention
    is local to the comparison. It has no effect on requirement evaluators.
    """
    service = create_application(sensor_random_seed=seed, time_step_s=0.01)
    service.request_start()
    peak_rpm = peak_egt = 0.0
    guards: set[str] = set()
    saturations: set[str] = set()

    def hold(
        demand: float, seconds: int, target_rpm: float
    ) -> tuple[OperatingPoint, float | None]:
        nonlocal peak_rpm, peak_egt
        service.set_throttle(demand)
        start = service.get_latest_snapshot().simulation_time_s
        crossing = None
        samples = []
        for _ in range(seconds * 100):
            s = service.step()
            samples.append(s)
            peak_rpm = max(peak_rpm, s.rotor_speed_rpm)
            peak_egt = max(peak_egt, s.exhaust_temperature_c)
            guards.update(dict(s.numerical_guards))
            saturations.update(dict(s.saturations))
            if crossing is None and abs(s.rotor_speed_rpm - target_rpm) <= 425.0:
                crossing = round(s.simulation_time_s - start, 2)
        return _mean_point(samples), crossing

    idle, _ = hold(0.0, 8, 19_000.0)
    full, up = hold(1.0, 11, 61_500.0)
    returned, down = hold(0.0, 11, 19_000.0)
    return StepComparison(
        seed,
        idle,
        full,
        returned,
        up,
        down,
        peak_rpm,
        peak_egt,
        tuple(sorted(guards)),
        tuple(sorted(saturations)),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0, help="Sensor noise seed")
    args = parser.parse_args()
    print(json.dumps(asdict(measure_steps(args.seed)), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
