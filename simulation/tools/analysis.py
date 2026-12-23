"""Read-only signal and event analysis with no simulation imports or resampling."""

import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path
from statistics import median

import numpy as np

from simulation.telemetry.signals import SIGNAL_UNITS


@dataclass(frozen=True)
class Recording:
    directory: Path
    metadata: dict
    events: tuple[dict, ...]
    report: dict
    definitions: dict
    times: np.ndarray
    signals: dict[str, np.ndarray]
    period_s: float
    source: str
    warnings: tuple[str, ...]

    @property
    def verdict(self) -> str:
        return self.report.get("overall_result", "NOT_RUN")

    @property
    def engine_label(self) -> str:
        """Use the recorded engine name even if two traces share one backend."""
        definition = self.metadata.get("engine_definition")
        if isinstance(definition, dict) and definition.get("display_name"):
            return str(definition["display_name"])
        return str(self.metadata.get("plant_model_id") or "samples")

    def origin(self, event: str | None) -> float:
        """Use the first occurrence unless a one-based #index is supplied."""
        if not event:
            return 0.0
        name, _, index = event.partition("#")
        matches = [e for e in self.events if e["event_type"] == name]
        occurrence = int(index or 1)
        if not 1 <= occurrence <= len(matches):
            raise ValueError(f"{self.directory.name} has no event {event}")
        return float(matches[occurrence - 1]["simulation_time_s"])

    def values(self, name: str) -> np.ndarray:
        if name not in self.signals:
            raise ValueError(f"{self.directory.name} lacks usable samples for {name}")
        unit = self.metadata.get("signal_units", {}).get(name, SIGNAL_UNITS[name])
        if unit != SIGNAL_UNITS[name]:
            raise ValueError(
                f"Incompatible units for {name} ({unit} vs {SIGNAL_UNITS[name]})"
            )
        return self.signals[name]

    def curve(self, name: str, offset: float) -> tuple[np.ndarray, np.ndarray]:
        """Keep native timestamps, breaking plot lines across absent rows."""
        times = self.times - offset
        gaps = np.where(np.diff(times) > 1.5 * self.period_s)[0] + 1
        return np.insert(times, gaps, np.nan), np.insert(
            self.values(name), gaps, np.nan
        )

    def checks(self, requirement: str | None = None) -> list[dict]:
        checks = self.report.get("requirement_results", [])
        if not requirement:
            return checks
        found = [c for c in checks if c["requirement_id"] == requirement]
        if not found:
            raise ValueError(f"{self.directory.name} has no result for {requirement}")
        return found

    def window(self, check: dict) -> tuple[float | None, float | None]:
        evidence = check["evidence"]
        evaluator = self.definitions.get(check["requirement_id"], {})
        action_id = evaluator.get("reference_action_id") or evidence.get(
            "relevant_action_id"
        )
        start = evidence.get("start_time_s")
        if start is None and action_id:
            start = next(
                (
                    a["execution_time_s"]
                    for a in self.report["action_results"]
                    if a["action_id"] == action_id and a["status"] == "EXECUTED"
                ),
                None,
            )
        end = evidence.get("end_time_s")
        if start is not None and end is None:
            duration = next(
                (
                    evaluator[k]
                    for k in (
                        "evaluation_duration_s",
                        "maximum_response_time_s",
                        "maximum_elapsed_s",
                        "maximum_settling_time_s",
                        "maximum_start_duration_s",
                    )
                    if evaluator.get(k) is not None
                ),
                None,
            )
            end = start + duration if duration is not None else float(self.times[-1])
        return start, end

    def configuration(self) -> dict:
        summary = self.metadata.get("configuration_summary", {})
        return {
            **{
                k: self.metadata.get(k)
                for k in (
                    "scenario_id",
                    "plant_model_id",
                    "plant_model_version",
                    "sensor_random_seed",
                    "scheduler_preset",
                    "git_commit",
                    "git_dirty",
                )
            },
            **{
                k: summary.get(k)
                for k in (
                    "engine_profile_id",
                    "engine_definition_version",
                    "fadec_calibration_id",
                    "fadec_calibration_version",
                )
            },
            **{
                k: self.signals[k][0]
                for k in ("ambient_temperature_c", "ambient_pressure_pa")
                if k in self.signals
            },
            "sample_period_s": round(self.period_s, 10),
            "source": self.source,
        }


def differences(recordings: list[Recording]) -> dict[str, list]:
    configs = [r.configuration() for r in recordings]
    return {
        key: [c.get(key) for c in configs]
        for key in sorted(set().union(*configs))
        if len({c.get(key) for c in configs}) > 1
    }


def _json(path: Path) -> dict:
    obj = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise ValueError(f"Invalid {path.name}")
    return obj


def load_recording(directory: Path) -> Recording:
    metadata = _json(directory / "metadata.json")
    warnings = []
    if metadata.get("completion_status") != "complete":
        warnings.append("Incomplete recording")
    if not str(metadata.get("telemetry_schema_version", "")).startswith("1."):
        raise ValueError("Unsupported telemetry schema")
    source = (
        "snapshots.csv" if (directory / "snapshots.csv").is_file() else "telemetry.csv"
    )
    report_file = directory / "requirements.json"
    report = _json(report_file) if report_file.exists() else {}
    if not report and metadata.get("scenario_id"):
        warnings.append("Missing requirement report")
    if report.get("snapshot_count") and source != "snapshots.csv":
        warnings.append("Missing verification samples, using telemetry")
    scenario = directory / "scenario.json"
    definitions = {
        r["requirement_id"]: r["evaluator"]
        for r in (_json(scenario).get("requirements", []) if scenario.exists() else [])
    }
    with (directory / "events.csv").open(newline="", encoding="utf-8") as stream:
        events = tuple(csv.DictReader(stream))
    if len(events) != metadata.get("event_count"):
        warnings.append("Event count mismatch")
    with (directory / source).open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or "simulation_time_s" not in reader.fieldnames:
            raise ValueError("Missing simulation time")
        columns = {key: [] for key in SIGNAL_UNITS if key in reader.fieldnames}
        times = []
        for row in reader:
            t = float(row["simulation_time_s"])
            if not math.isfinite(t) or (times and t <= times[-1]):
                raise ValueError(
                    "Simulation times must be finite and strictly increasing"
                )
            times.append(t)
            for key, values in columns.items():
                cell = row[key]
                value = float(cell) if cell else math.nan
                if cell and not math.isfinite(value):
                    raise ValueError(f"Nonfinite {key} at {t} s")
                values.append(value)
    if not times:
        raise ValueError(f"{source} contains no samples")
    expected = (
        report.get("snapshot_count", metadata.get("verification_snapshot_count"))
        if source == "snapshots.csv"
        else metadata.get("telemetry_sample_count")
    )
    if expected != len(times):
        warnings.append(f"{source} count mismatch")
    period = median(np.diff(times)) if len(times) > 1 else 0
    if not period:
        warnings.append("Only one sample")
    elif np.any(np.diff(times) > 1.5 * period):
        warnings.append("Sampling gaps")
    signals = {
        key: np.asarray(values)
        for key, values in columns.items()
        if any(math.isfinite(v) for v in values)
    }
    return Recording(
        directory,
        metadata,
        events,
        report,
        definitions,
        np.asarray(times),
        signals,
        float(period),
        source,
        tuple(warnings),
    )


def describe(recordings: list[Recording], *, events: bool = False) -> str:
    lines = []
    for index, record in enumerate(recordings, 1):
        lines.append(
            f"Run {index} {record.directory} {record.verdict} "
            f"{record.source} {record.period_s:g} s"
        )
        lines.extend(f"WARNING {w}" for w in record.warnings)
        lines.append(
            "Available signals  "
            + ", ".join(f"{k} [{SIGNAL_UNITS[k]}]" for k in record.signals)
        )
        for check in record.checks():
            name = check["requirement_id"]
            definition = record.definitions.get(name, {})
            lines.append(
                f"{name} {check['status']} {check['message']} "
                f"window {record.window(check)} s  {json.dumps(definition, ensure_ascii=False)}"
            )
        if events:
            lines.extend(
                f"{e['simulation_time_s']} s  {e['event_type']}  {e['message']}"
                for e in record.events
            )
    lines.extend(f"{k}  {v}" for k, v in differences(recordings).items())
    return "\n".join(lines)
