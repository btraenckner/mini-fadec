"""TC-SENS-003 — EGT dropout response.

Requirements: FADEC-SENS-003.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.scenarios.definitions import Scenario
from simulation.sensors.fault_injection import DropoutSensorFault, SensorChannel
from simulation.test_cases.commands import run_case, start_recording
from simulation.test_cases.dropout import dropout_checks


def egt_sensor_dropout_scenario() -> Scenario:
    run = start_recording("scenario_egt_dropout")
    run.at(0.10).start_engine()
    run.when_state("IDLE", by_s=12.0).set_throttle(
        0.6,
        name="set_running_throttle",
        description="Establish stable running operation",
    )
    run.after(4.0, by_s=22.0).inject_sensor_fault(
        SensorChannel.EXHAUST_TEMPERATURE,
        DropoutSensorFault(),
        name="inject_dropout",
        description="Inject EGT sensor dropout",
    )
    return run.finish(
        scenario_id="SCN-FAULT-002",
        name="egt_sensor_dropout",
        description="Stable operation followed by EGT sensor dropout.",
        max_duration_s=24.0,
        end_state="FAULT",
        tags=("fault", "sensor", "egt", "regression"),
        requirements=dropout_checks(SensorChannel.EXHAUST_TEMPERATURE),
    )


if __name__ == "__main__":
    run_case("TC-SENS-003")
