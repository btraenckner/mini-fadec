"""Reproduce the talk's one-change-at-a-time SIL experiments.

Use the project's Python environment. Each scenario creates its own recording.
These are diagnostic runs, separate from the formal campaign verdicts.
"""

from dataclasses import replace

from simulation.configuration.profiles import get_engine_profile
from simulation.scenarios.library import large_throttle_step_scenario
from simulation.scenarios.runner import ScenarioRunner


def variants():
    p = get_engine_profile("jetcat-p1000-pro")
    e, c = p.engine_definition, p.fadec_calibration
    yield "Reference", ScenarioRunner(engine_profile=p.profile_id)
    yield "P550 plant", ScenarioRunner(engine_profile="jetcat-p550-pro")
    protection = c.fuel_protection
    acceleration = replace(
        protection.acceleration, soft_acceleration_limit_rpm_per_s=35_000.0
    )
    changed = replace(
        c,
        calibration_version="2.0.0-test-soft35",
        fuel_protection=replace(protection, acceleration=acceleration),
    )
    yield (
        "Control calibration",
        ScenarioRunner(engine_definition=e, fadec_calibration=changed),
    )
    lag = replace(e.plant.pathsim, fuel_time_constant_s=0.30)
    fuel = replace(
        e, definition_version="2.0.0-test-lag300", plant=replace(e.plant, pathsim=lag)
    )
    yield "Fuel response", ScenarioRunner(engine_definition=fuel, fadec_calibration=c)
    noise = replace(e.sensors.rotor_speed, noise_standard_deviation_rpm=50.0)
    sensor = replace(
        e,
        definition_version="2.0.0-test-noise50",
        sensors=replace(e.sensors, rotor_speed=noise),
    )
    yield "Speed sensor", ScenarioRunner(engine_definition=sensor, fadec_calibration=c)


def main():
    print("SCN-TRANSIENT-001  /  seed 0  /  diagnostic scenarios")
    print(
        f"{'Configuration':<21} {'Overshoot':>11}   {'Check':<12} {'Settling':>10}   {'Scenario':<12}"
    )
    for name, runner in variants():
        result = runner.run_scenario(large_throttle_step_scenario())
        checks = {r.requirement_id: r for r in result.requirement_results}
        peak = checks["REQ-TRANSIENT-OVERSHOOT"]
        dwell = checks["REQ-TRANSIENT-SETTLING"]
        value = peak.evidence.measured_value
        overshoot = f"{value:.3f}%" if isinstance(value, (int, float)) else "—"
        settling = (
            f"{dwell.evidence.measured_value:.3f} s"
            if dwell.status.value == "PASS"
            else "—"
        )
        print(
            f"{name:<21} {overshoot:>11}   {peak.status.value:<12} {settling:>10}   {result.overall_status.value:<12}"
        )
        for r in checks.values():
            if r.status.value != "PASS":
                print(f"    {r.requirement_id}   {r.status.value}   {r.message}")
        print(f"    {result.run_directory}", flush=True)


if __name__ == "__main__":
    main()
