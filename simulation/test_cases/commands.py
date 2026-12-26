"""Build the same typed, serializable procedures used by the live and campaign runners."""

import math
import sys
from dataclasses import dataclass, field

from simulation.operation.engine_state import EngineOperatingState
from simulation.scenarios.actions import (
    AddMarkerAction,
    ClearSensorFaultAction,
    InjectSensorFaultAction,
    RequestManualFaultAction,
    RequestResetAction,
    RequestShutdownAction,
    ScenarioAction,
    SetFuelDeliveryFaultAction,
    SetThrottleAction,
    StartEngineAction,
)
from simulation.scenarios.conditions import (
    AllConditions,
    ElapsedAfterActionCondition,
    EngineStateEqualsCondition,
    EventTypeObservedCondition,
    ScenarioCondition,
)
from simulation.scenarios.definitions import RecordingConfiguration, Scenario
from simulation.scenarios.triggers import (
    AtTimeTrigger,
    ScenarioTrigger,
    WhenConditionTrigger,
)
from simulation.sensors.fault_injection import SensorChannel, SensorFaultDefinition
from simulation.telemetry.events import EventType
from simulation.verification.requirements import (
    Requirement,
    RequirementCategory,
    RequirementCriticality,
    RequirementEvaluator,
)


def run_case(test_id: str) -> None:
    """Use the campaign CLI, including its profile, seed, output and exit-code rules."""
    from simulation.campaigns.cli import main

    raise SystemExit(main(["test", test_id, *sys.argv[1:]]))


def start_recording(name: str) -> "Script":
    """The runner starts one recording before the first action and finalizes it on exit."""
    return Script(RecordingConfiguration(run_name=name))


@dataclass
class Script:
    """Describe actions without advancing a clock or touching a live engine."""

    recording: RecordingConfiguration
    _actions: list[ScenarioAction] = field(default_factory=list, init=False)

    def at(self, seconds: float) -> "Command":
        if not math.isfinite(seconds):
            raise ValueError("Simulation time must be finite")
        return Command(self._actions, AtTimeTrigger(seconds))

    def when(self, *conditions: ScenarioCondition, by_s: float) -> "Command":
        """by_s is the absolute simulation deadline, measured from the start of the run."""
        if not math.isfinite(by_s) or not conditions:
            raise ValueError("Provide a condition and a finite deadline")
        condition = conditions[0] if len(conditions) == 1 else AllConditions(conditions)
        return Command(self._actions, WhenConditionTrigger(condition, timeout_s=by_s))

    def when_state(self, state: str, *, by_s: float) -> "Command":
        return self.when(
            EngineStateEqualsCondition(EngineOperatingState(state)), by_s=by_s
        )

    def when_event(self, event: EventType, *, by_s: float) -> "Command":
        return self.when(EventTypeObservedCondition(event), by_s=by_s)

    def after(
        self,
        seconds: float,
        *,
        by_s: float,
        since: str | None = None,
        also: ScenarioCondition | None = None,
    ) -> "Command":
        """Delay from the preceding command, or from the named command when given."""
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError("Delay must be finite and non-negative")
        if not self._actions:
            raise ValueError("after() needs a preceding command")
        if since is not None and not any(a.action_id == since for a in self._actions):
            raise ValueError(f"No preceding command named {since!r}")
        delay = ElapsedAfterActionCondition(
            since or self._actions[-1].action_id, seconds
        )
        if also is not None:
            return self.when(delay, also, by_s=by_s)
        return self.when(delay, by_s=by_s)

    def finish(
        self,
        *,
        scenario_id: str,
        name: str,
        description: str,
        max_duration_s: float,
        requirements: tuple[Requirement, ...],
        tags: tuple[str, ...],
        end_state: str,
        time_step_s: float | None = None,
    ) -> Scenario:
        """Record until all actions finish and the engine reaches the expected state."""
        return Scenario(
            scenario_id=scenario_id,
            name=name,
            description=description,
            max_duration_s=max_duration_s,
            time_step_s=time_step_s,
            actions=tuple(self._actions),
            requirements=requirements,
            tags=tags,
            recording=self.recording,
            expected_terminal_condition=EngineStateEqualsCondition(
                EngineOperatingState(end_state)
            ),
        )


@dataclass(frozen=True)
class Command:
    """One trigger bound to the script being built. Names link stimuli to checks."""

    actions: list[ScenarioAction]
    trigger: ScenarioTrigger

    def _name(self, name: str | None, default: str) -> str:
        """Number repeated commands without changing explicitly named check anchors."""
        if name is not None:
            return name
        used = {action.action_id for action in self.actions}
        candidate = default
        index = 2
        while candidate in used:
            candidate = f"{default}_{index}"
            index += 1
        return candidate

    def start_engine(
        self, *, name: str | None = None, description: str = "Request startup"
    ) -> None:
        self.actions.append(
            StartEngineAction(
                action_id=self._name(name, "start"),
                description=description,
                trigger=self.trigger,
            )
        )

    def set_throttle(
        self,
        demand: float,
        *,
        name: str | None = None,
        description: str = "Set throttle demand",
    ) -> None:
        # The schedule test deliberately sends out-of-range values to exercise clamping.
        self.actions.append(
            SetThrottleAction(
                action_id=self._name(name, "set_throttle"),
                description=description,
                trigger=self.trigger,
                throttle_demand=demand,
            )
        )

    def shutdown(
        self, *, name: str | None = None, description: str = "Request shutdown"
    ) -> None:
        self.actions.append(
            RequestShutdownAction(
                action_id=self._name(name, "shutdown"),
                description=description,
                trigger=self.trigger,
            )
        )

    def request_fault(
        self, *, name: str | None = None, description: str = "Request a manual fault"
    ) -> None:
        self.actions.append(
            RequestManualFaultAction(
                action_id=self._name(name, "request_fault"),
                description=description,
                trigger=self.trigger,
            )
        )

    def reset_fadec(
        self, *, name: str | None = None, description: str = "Request FADEC reset"
    ) -> None:
        self.actions.append(
            RequestResetAction(
                action_id=self._name(name, "reset"),
                description=description,
                trigger=self.trigger,
            )
        )

    def block_fuel_delivery(
        self, *, name: str | None = None, description: str = "Block fuel delivery"
    ) -> None:
        self.actions.append(
            SetFuelDeliveryFaultAction(
                action_id=self._name(name, "block_fuel_delivery"),
                description=description,
                trigger=self.trigger,
                active=True,
            )
        )

    def inject_sensor_fault(
        self,
        channel: SensorChannel,
        fault: SensorFaultDefinition,
        *,
        name: str | None = None,
        description: str = "Inject sensor fault",
    ) -> None:
        self.actions.append(
            InjectSensorFaultAction(
                action_id=self._name(name, "inject_fault"),
                description=description,
                trigger=self.trigger,
                channel=channel,
                fault=fault,
            )
        )

    def clear_sensor_fault(
        self,
        channel: SensorChannel,
        *,
        name: str | None = None,
        description: str = "Clear sensor fault",
    ) -> None:
        self.actions.append(
            ClearSensorFaultAction(
                action_id=self._name(name, "clear_fault"),
                description=description,
                trigger=self.trigger,
                channel=channel,
            )
        )

    def mark(
        self, text: str, *, name: str | None = None, description: str = "Add marker"
    ) -> None:
        self.actions.append(
            AddMarkerAction(
                action_id=self._name(name, "marker"),
                description=description,
                trigger=self.trigger,
                marker_text=text,
            )
        )


def check(
    requirement_id: str,
    description: str,
    category: RequirementCategory,
    evaluator: RequirementEvaluator,
    criticality: RequirementCriticality = RequirementCriticality.MAJOR,
) -> Requirement:
    return Requirement(
        requirement_id=requirement_id,
        description=description,
        category=category,
        evaluator=evaluator,
        criticality=criticality,
    )
