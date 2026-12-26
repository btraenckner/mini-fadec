"""TC-SENS-004 — Sensor fault and recovery matrix.

Requirements: FADEC-SENS-004.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.scenarios.conditions import SensorHealthEqualsCondition
from simulation.scenarios.definitions import Scenario
from simulation.sensors.fault_injection import (
    BiasSensorFault,
    DriftSensorFault,
    DropoutSensorFault,
    ExcessiveNoiseSensorFault,
    ForcedValueSensorFault,
    SensorChannel,
    SensorFaultDefinition,
    StuckSensorFault,
)
from simulation.test_cases.commands import check, run_case, start_recording
from simulation.test_cases.tc_act_001 import check_fuel_bounds
from simulation.validation.sensor_validation import ChannelHealth
from simulation.verification.evaluators import SensorFaultMatrixRequirementEvaluator
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def sensor_fault_matrix_scenario(channel: SensorChannel) -> Scenario:
    channel_name = channel.value
    run = start_recording(f"scenario_{channel_name}_sensor_fault_matrix")
    run.at(0.10).start_engine()
    run.when_state("IDLE", by_s=12.0).set_throttle(
        0.5,
        name="set_running_throttle",
        description="Establish a stable test condition",
    )
    for index, (fault_name, fault, duration_s) in enumerate(_fault_matrix(channel)):
        # Stabilise first, then allow time for recovery between faults.
        run.after(4.0 if index == 0 else 0.40, by_s=22.0).inject_sensor_fault(
            channel,
            fault,
            name=f"inject_{fault_name}",
            description=f"Inject {channel_name} {fault_name} fault",
        )
        run.after(duration_s, by_s=23.0).clear_sensor_fault(
            channel,
            name=f"clear_{fault_name}",
            description=f"Clear {channel_name} {fault_name} fault",
        )
    run.after(
        0.40, also=SensorHealthEqualsCondition(channel, ChannelHealth.VALID), by_s=24.0
    ).mark(
        f"{channel_name} fault matrix recovery complete",
        name="matrix_recovery_complete",
        description="Close the channel recovery evidence window",
    )
    return run.finish(
        scenario_id="SCN-SENS-004"
        if channel is SensorChannel.ROTOR_SPEED
        else "SCN-SENS-005",
        name=f"{channel_name}_sensor_fault_matrix",
        description=(
            f"Apply bias, drift, stuck, forced-value, excessive-noise, and "
            f"dropout faults to the {channel_name} channel and clear each one."
        ),
        max_duration_s=25.0,
        end_state="FAULT",
        tags=("sensor", "fault-matrix", channel_name, "regression"),
        requirements=checks(channel),
    )


def _fault_matrix(
    channel: SensorChannel,
) -> tuple[tuple[str, SensorFaultDefinition, float], ...]:
    if channel is SensorChannel.ROTOR_SPEED:
        return (
            ("bias", BiasSensorFault(offset=100.0), 0.45),
            ("drift", DriftSensorFault(rate_per_second=500.0), 0.45),
            ("stuck", StuckSensorFault(), 0.45),
            ("forced_value", ForcedValueSensorFault(value=84_000.0), 0.20),
            ("excessive_noise", ExcessiveNoiseSensorFault(50.0), 0.45),
            ("dropout", DropoutSensorFault(), 0.05),
        )
    return (
        ("bias", BiasSensorFault(offset=2.0), 0.45),
        ("drift", DriftSensorFault(rate_per_second=5.0), 0.45),
        ("stuck", StuckSensorFault(), 0.45),
        ("forced_value", ForcedValueSensorFault(value=550.0), 0.20),
        ("excessive_noise", ExcessiveNoiseSensorFault(0.5), 0.45),
        ("dropout", DropoutSensorFault(), 0.05),
    )


def checks(channel: SensorChannel) -> tuple[Requirement, ...]:
    channel_name = channel.value
    return (
        check(
            f"REQ-{channel_name.upper()}-FAULT-MATRIX",
            "Every supported fault and its recovery shall be captured.",
            RequirementCategory.SENSOR_FAULT_RESPONSE,
            SensorFaultMatrixRequirementEvaluator(channel),
            RequirementCriticality.MAJOR,
        ),
        check_fuel_bounds(f"REQ-{channel_name.upper()}-MATRIX"),
    )


if __name__ == "__main__":
    run_case("TC-SENS-004")
