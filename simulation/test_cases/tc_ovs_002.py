"""TC-OVS-002 — Hard-overspeed cutoff.

Requirements: FADEC-OVS-002.
"""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from simulation.scenarios.definitions import Scenario
from simulation.sensors.fault_injection import DriftSensorFault, SensorChannel
from simulation.telemetry.events import EventType
from simulation.test_cases.commands import check, run_case, start_recording
from simulation.test_cases.tc_act_001 import check_fuel_bounds
from simulation.test_cases.tc_act_002 import check_fault_fuel
from simulation.test_cases.tc_prot_001 import check_hard_cutoff
from simulation.verification.evaluators import (
    EventObservedRequirementEvaluator,
    FaultResponseTimeRequirementEvaluator,
    FuelCutoffResponseRequirementEvaluator,
)
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
)


def hard_overspeed_scenario() -> Scenario:
    run = start_recording("scenario_hard_overspeed")
    run.at(0.10).start_engine()
    run.when_state("IDLE", by_s=12.0).set_throttle(
        0.6,
        name="set_running_throttle",
        description="Establish stable running operation",
    )
    run.after(5.0, by_s=22.0).inject_sensor_fault(
        SensorChannel.ROTOR_SPEED,
        DriftSensorFault(rate_per_second=8000.0),
        name="inject_speed_drift",
        description="Inject gradual validated speed drift through hard overspeed",
    )
    return run.finish(
        scenario_id="SCN-PROT-002",
        name="hard_overspeed",
        description="Validated gradual speed drift through the hard overspeed threshold.",
        max_duration_s=38.0,
        end_state="FAULT",
        tags=("protection", "overspeed", "hard", "regression"),
        requirements=checks(),
    )


def checks() -> tuple[Requirement, ...]:
    return (
        check(
            "REQ-HARD-OVERSPEED-EVENT",
            "Hard overspeed activation shall be recorded.",
            RequirementCategory.PROTECTION,
            EventObservedRequirementEvaluator(EventType.HARD_OVERSPEED_ACTIVATED),
            RequirementCriticality.CRITICAL,
        ),
        check(
            "REQ-HARD-CRITICAL-REQUEST",
            "Hard overspeed shall request critical protection.",
            RequirementCategory.PROTECTION,
            EventObservedRequirementEvaluator(EventType.CRITICAL_PROTECTION_REQUESTED),
            RequirementCriticality.CRITICAL,
        ),
        check(
            "REQ-HARD-FUEL-CUTOFF",
            "Hard overspeed shall produce zero fuel within one simulation step.",
            RequirementCategory.ACTUATOR_SAFETY,
            FuelCutoffResponseRequirementEvaluator(
                reference_event_type=EventType.HARD_OVERSPEED_ACTIVATED,
                maximum_response_time_s=0.01,
            ),
            RequirementCriticality.CRITICAL,
        ),
        check(
            "REQ-HARD-FAULT",
            "Hard overspeed shall transition to FAULT after the injected drift.",
            RequirementCategory.PROTECTION,
            FaultResponseTimeRequirementEvaluator(
                "inject_speed_drift",
                maximum_response_time_s=20.0,
            ),
            RequirementCriticality.CRITICAL,
        ),
        check_fault_fuel(),
        check_hard_cutoff(),
        check_fuel_bounds("REQ-HARD"),
    )


if __name__ == "__main__":
    run_case("TC-OVS-002")
