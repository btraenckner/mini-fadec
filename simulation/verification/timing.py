"""Observe completed scheduler releases without advancing simulation time."""

from dataclasses import dataclass

from simulation.scheduling.config import SchedulerConfig


@dataclass(frozen=True)
class TimingEvidence:
    ticks: int
    executions: tuple[tuple[str, int], ...]
    first_mismatch: str | None
    snapshots_due: int


class ReleaseAudit:
    """Compare actual dispatch order and counts to the immutable task contract."""

    def __init__(self, config: SchedulerConfig):
        self.tasks = sorted(
            (task for task in config.tasks if task.enabled),
            key=lambda task: (task.priority, task.name),
        )
        self.counts = {task.name: 0 for task in self.tasks}
        self.ticks = 0
        self.first_mismatch: str | None = None

    def observe(self, tick: int, actual: tuple[str, ...]) -> None:
        expected = tuple(
            task.name
            for task in self.tasks
            if tick >= task.phase_offset_ticks
            and (tick - task.phase_offset_ticks) % task.period_ticks == 0
        )
        if (tick != self.ticks or actual != expected) and self.first_mismatch is None:
            self.first_mismatch = (
                f"Expected tick {self.ticks}, observed {tick}. "
                f"Expected tasks {expected}, observed {actual}"
            )
        for name in actual:
            self.counts[name] = self.counts.get(name, 0) + 1
        self.ticks += 1

    def evidence(self) -> TimingEvidence:
        return TimingEvidence(
            self.ticks,
            tuple(self.counts.items()),
            self.first_mismatch,
            self.counts.get("snapshot", 0),
        )
