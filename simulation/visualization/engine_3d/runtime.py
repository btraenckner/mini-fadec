"""Small presentation adapter over the existing Mini-FADEC application."""

from simulation.application.factory import create_application
from simulation.configuration import JETCAT_P1000_PRO_PROFILE_ID
from simulation.plants.factory import plant_selection_for
from simulation.plants.types import PlantModelKind
from simulation.sensors.fault_injection import (
    DropoutSensorFault,
    SensorChannel,
    StuckSensorFault,
)
from simulation.telemetry.snapshot import SimulationSnapshot


def _reading(snapshot: SimulationSnapshot, channel: SensorChannel) -> dict:
    rpm = channel is SensorChannel.ROTOR_SPEED
    prefix = "rotor_speed" if rpm else "exhaust_temperature"
    quantity = prefix + ("_rpm" if rpm else "_c")
    return {
        "model": getattr(snapshot, quantity),
        "raw": getattr(snapshot, "measured_" + quantity),
        "validated": getattr(snapshot, "validated_" + quantity),
        "held": getattr(snapshot, prefix + "_value_is_held"),
        "health": getattr(snapshot, prefix + "_health").value,
        "reason": getattr(snapshot, prefix + "_diagnostic_reason").value,
        "fault": getattr(snapshot, prefix + "_fault_type"),
        "period": getattr(snapshot, prefix + "_sensor_sample_period_s"),
    }


def frame(snapshot: SimulationSnapshot) -> dict:
    """Keep plant truth, raw readings, and FADEC feedback distinct."""
    diagnostics = snapshot.plant_diagnostics
    return {
        "time": snapshot.simulation_time_s,
        "state": snapshot.operating_state.value,
        "rpm": _reading(snapshot, SensorChannel.ROTOR_SPEED),
        "egt": _reading(snapshot, SensorChannel.EXHAUST_TEMPERATURE),
        "thrust": snapshot.estimated_thrust_n,
        "flow": snapshot.estimated_fuel_flow_ml_min,
        "limiter": snapshot.active_protection_limiter.value,
        "combustion": diagnostics.combustion_effectiveness if diagnostics else 0,
        "fuel": diagnostics.effective_fuel if diagnostics else 0,
        "throttle": snapshot.throttle_demand,
    }


class EngineSession:
    """An isolated, browser-paced simulation. No wall-clock thread or hardware."""

    def __init__(self) -> None:
        self.service = create_application(
            engine_profile=JETCAT_P1000_PRO_PROFILE_ID,
            plant_config=plant_selection_for(PlantModelKind.PATHSIM_GREYBOX_V1),
            time_step_s=0.01,
        )
        self.faults = {channel: "none" for channel in SensorChannel}

    def initial(self) -> dict:
        profile = self.service.engine_definition
        hardware = profile.hardware
        return {
            "profile": profile.display_name,
            "backend": self.service.get_latest_snapshot().plant_model_id,
            "length": hardware.length_mm,
            "diameter": hardware.diameter_mm,
            "maxRPM": hardware.maximum_speed_rpm,
            "stoppedRPM": self.service.fadec_calibration.state_machine.stopped_speed_threshold_rpm,
            "maxEGT": hardware.maximum_exhaust_temperature_c,
            "timeStep": self.service.time_step_s,
            "sample": frame(self.service.get_latest_snapshot()),
        }

    def advance(
        self, steps: int, throttle: int, command: str, rpm: str, egt: str
    ) -> dict:
        """Validate the entire update before issuing any simulation requests."""
        commands = {
            "start": self.service.request_start,
            "shutdown": self.service.request_shutdown,
            "reset": self.service.request_reset,
        }
        faults = {
            "none": None,
            "dropout": DropoutSensorFault,
            "stuck": StuckSensorFault,
        }
        if type(steps) is not int or not 1 <= steps <= 25:
            raise ValueError("Invalid step count")
        if type(throttle) is not int or not 0 <= throttle <= 100:
            raise ValueError("Invalid throttle")
        if command not in ("", *commands) or rpm not in faults or egt not in faults:
            raise ValueError("Unknown request")

        if command:
            commands[command]()
        if self.service.get_latest_snapshot().throttle_demand != throttle / 100:
            self.service.set_throttle(throttle / 100)
        for channel, kind in (
            (SensorChannel.ROTOR_SPEED, rpm),
            (SensorChannel.EXHAUST_TEMPERATURE, egt),
        ):
            if self.faults[channel] == kind:
                continue
            fault = faults[kind]
            if fault is None:
                self.service.clear_sensor_fault(channel)
            else:
                self.service.inject_sensor_fault(channel, fault())
            self.faults[channel] = kind
        for _ in range(steps):
            sample = self.service.step()
        return frame(sample)

    def close(self) -> None:
        self.service.close(completed=True)
