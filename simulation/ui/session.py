"""Single-owner live session. Only this worker advances a DashboardSimulation."""

from dataclasses import dataclass
from queue import Empty, Queue
from threading import Lock
from time import monotonic

import numpy as np
from PySide6.QtCore import QThread, Signal

from simulation.application.dashboard_model import DashboardSimulation
from simulation.scenarios.runner import ScenarioProgress
from simulation.scheduling.diagnostics import SchedulerDiagnostics
from simulation.sensors.fault_injection import SensorChannel
from simulation.telemetry.events import SimulationEvent
from simulation.telemetry.recorder import RunRecordingSummary
from simulation.telemetry.snapshot import SimulationSnapshot
from simulation.verification.results import ScenarioResult


@dataclass(frozen=True)
class Frame:
    snapshot: SimulationSnapshot
    history: dict[str, np.ndarray]
    events: tuple[SimulationEvent, ...]
    progress: ScenarioProgress | None
    result: ScenarioResult | None
    timing: SchedulerDiagnostics
    profile: str | None
    recording: bool
    summary: RunRecordingSummary | None
    recording_path: str
    playing: bool
    model: dict
    profile_info: dict
    sensor_faults: tuple[str, str]
    fuel_loss: bool
    plant_error: str | None

    @property
    def restart_required(self) -> bool:
        return self.plant_error is not None


HISTORY = (
    "times_s",
    "speed_setpoints_rpm",
    "rotor_speeds_rpm",
    "measured_rotor_speeds_rpm",
    "validated_rotor_speeds_rpm",
    "exhaust_temperatures_c",
    "measured_exhaust_temperatures_c",
    "validated_exhaust_temperatures_c",
    "requested_fuel_commands",
    "allowed_fuel_commands",
    "estimated_thrusts_n",
)


class LiveSession(QThread):
    """Commands are serialized. Replace pending display frames without losing recorder samples."""

    acknowledged = Signal(str, str, bool)
    failure = Signal(str)

    def __init__(self, sim: DashboardSimulation):
        super().__init__()
        self.sim = sim
        self.commands = Queue()
        self._lock = Lock()
        self._latest = None
        self._playing = False
        self._config = None
        self._last_frame = 0.0
        self._saved_scenario_path = ""

    def send(self, name, *args):
        self.commands.put((name, args))

    def take(self):
        with self._lock:
            frame, self._latest = self._latest, None
        return frame

    def _publish(self):
        sim = self.sim
        if self._config is None:
            self._config = (sim.get_plant_metadata(), sim.get_engine_profile_metadata())
        history = {
            field: np.array(getattr(sim.history, field), dtype=float)
            for field in HISTORY
        }
        result = sim.scenario_result if sim.scenario_mode_active else None
        # Inspect keeps pointing to the scenario saved by Restart until a new
        # manual recording takes its place.
        rec = None if self._saved_scenario_path else sim.service.get_recording_status()
        path = str(rec.run_directory) if rec else self._saved_scenario_path
        if result is not None:
            path = str(result.run_directory or "")
        snapshot = sim.get_latest_snapshot()
        # A command may change the injector while the sample clock is paused.
        # Keep the last actual measurement intact until the next sample.
        faults = (
            (snapshot.rotor_speed_fault, snapshot.exhaust_temperature_fault)
            if sim.scenario_mode_active
            else (
                sim.service.describe_sensor_fault(SensorChannel.ROTOR_SPEED),
                sim.service.describe_sensor_fault(SensorChannel.EXHAUST_TEMPERATURE),
            )
        )
        frame = Frame(
            snapshot,
            history,
            sim.get_recent_events()[-200:],
            sim.scenario_progress if sim.scenario_mode_active else None,
            result,
            sim.get_scheduler_diagnostics(),
            sim.selected_engine_profile_id,
            sim.service.recorder.is_recording,
            rec,
            path,
            self._playing,
            *self._config,
            faults,
            snapshot.fuel_delivery_fault_active
            if sim.scenario_mode_active
            else sim.coordinator.fuel_delivery_fault_active,
            sim.service.plant_error,
        )
        with self._lock:
            self._latest = frame
        self._last_frame = monotonic()

    def _execute(self, name, args):
        sim = self.sim
        if name == "restart":
            self._playing = False
            result = sim.start_new_session()
            self._config = None
            message = "Live simulation restarted at 0 s. The engine is OFF."
            if result is not None:
                self._saved_scenario_path = str(result.run_directory or "")
                message += f"  Scenario {result.overall_status.value}  {self._saved_scenario_path}"
            return message
        if sim.service.restart_required:
            raise RuntimeError("Choose Restart sim to recover from the plant error.")
        if name == "play":
            self._playing = bool(args[0])
        elif name == "runner":
            self._playing = False
            sim.select_scenario(args[0])
            sim.enter_runner_mode()
        elif name == "scenario":
            sim.select_scenario(args[0])
            sim.start_selected_scenario()
            self._config = None
            self._playing = sim.scenario_is_running
        elif name == "cancel":
            if sim.scenario_is_running:
                sim.cancel_scenario()
            self._playing = False
        elif name == "manual":
            sim.return_to_manual_mode()
            self._config = None
            self._playing = False
        elif sim.scenario_mode_active:
            raise RuntimeError("Return to manual mode before changing the simulation")
        elif name in ("profile", "plant", "scheduler"):
            {
                "profile": sim.select_engine_profile,
                "plant": sim.select_plant_model,
                "scheduler": sim.select_scheduler_preset,
            }[name](args[0])
            self._config = None
            if name == "profile":
                self._playing = False
                return f"Installed {sim.service.engine_definition.display_name} at 0 s. P1000-PRO FADEC unchanged."
        elif name == "record":
            path = sim.service.start_recording(args[0] or None)
            self._saved_scenario_path = ""
            return f"Recording in {path}"
        elif name == "stop":
            sim.service.stop_recording()
            return "Recording finalized"
        elif name == "throttle":
            sim.controls.set_throttle(args[0])
        elif name == "step":
            if self._playing:
                raise RuntimeError("Pause before advancing one simulation step")
            sim.advance(sim.time_step_s)
        elif name == "marker":
            sim.service.add_marker(args[0])
            return "Added marker   /   " + args[0]
        elif name == "fuel":
            sim.service.set_fuel_delivery_fault(args[0])
        elif name in ("inject", "clear", "clear_all"):
            channel, mode, value = args
            c = sim.sensor_fault_controls
            c.select_channel(channel)
            c.select_fault_type(mode)
            c.set_value_text(value)
            try:
                return {
                    "inject": c.inject,
                    "clear": c.clear_selected,
                    "clear_all": c.clear_all,
                }[name](sim.service)
            except ValueError as exc:
                raise ValueError(f"Invalid fault input: {exc}") from exc
        else:
            actions = {
                "start": sim.controls.request_startup,
                "shutdown": sim.controls.request_shutdown,
                "reset": sim.controls.request_reset,
                "fault": sim.controls.request_fault,
            }
            actions[name]()
            self._playing = True
        return ""

    def run(self):
        previous = monotonic()
        try:
            self._publish()
            while not self.isInterruptionRequested():
                try:
                    name, args = self.commands.get(
                        timeout=0.01 if self._playing else 0.05
                    )
                except Empty:
                    name = ""
                if name:
                    try:
                        message = self._execute(name, args)
                    except (
                        ValueError,
                        TypeError,
                        KeyError,
                        RuntimeError,
                        OSError,
                    ) as exc:
                        self._publish()
                        self.acknowledged.emit(name, str(exc), False)
                    else:
                        # Slider updates are continuous. Sample their effect on the
                        # next frame instead of copying the history for every pixel.
                        if name != "throttle":
                            self._publish()
                            self.acknowledged.emit(name, message, True)
                    if name in (
                        "play",
                        "restart",
                        "scenario",
                        "manual",
                        "profile",
                        "plant",
                        "scheduler",
                    ):
                        previous = monotonic()
                now = monotonic()
                if self._playing and now - previous >= 0.009:
                    try:
                        self.sim.advance(now - previous)
                    except Exception as exc:
                        self._playing = False
                        self.failure.emit(str(exc))
                    previous = now
                    if self.sim.scenario_mode_active and self.sim.scenario_result:
                        self._playing = False
                    if not self._playing or now - self._last_frame >= 0.05:
                        self._publish()
                elif not self._playing:
                    previous = now
        except Exception as exc:
            self.failure.emit(str(exc))
        finally:
            try:
                self.sim.close()
            except Exception as exc:
                self.failure.emit(f"Finalization failed. {exc}")
