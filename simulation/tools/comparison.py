"""Diagnostic plots of native samples, acceptance windows and event times."""

import textwrap
from pathlib import Path

import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import Figure

from simulation.telemetry.signals import signal_label
from simulation.tools.analysis import Recording, differences
from simulation.ui.design import ROLES, T, plot_style, signal_role

COLORS = T.series


def bounds(r: Recording, check: dict, signal: str) -> list[tuple[str, float]]:
    evaluator = r.definitions.get(check["requirement_id"], {})
    kind = evaluator.get("type")
    evidence = check["evidence"]
    if (
        kind == "AccelerationLimitRequirementEvaluator"
        and signal == "rotor_acceleration_rpm_per_s"
    ):
        return [
            (
                "Hard limit + tolerance",
                evaluator["maximum_acceleration_rpm_per_s"]
                + evaluator["tolerance_rpm_per_s"],
            )
        ]
    if (
        kind == "TrueEgtWithinConfiguredLimitRequirementEvaluator"
        and signal == "exhaust_temperature_c"
    ):
        if evidence.get("upper_limit") is not None:
            return [("Transient limit", evidence["upper_limit"])]
    if (
        kind == "ActuatorInvariantRequirementEvaluator"
        and evaluator.get("invariant") == "FUEL_BOUNDED"
        and signal in ("requested_fuel_command", "allowed_fuel_command")
    ):
        return [("Lower", 0), ("Upper", 1)]
    if evaluator.get("signal") == signal:
        target = evaluator.get("target")
        if target and kind == "OvershootRequirementEvaluator":
            return [
                (
                    "Overshoot limit",
                    target * (1 + evaluator["maximum_overshoot_percent"] / 100),
                )
            ]
        if target and kind == "SettlingTimeRequirementEvaluator":
            delta = (
                target * evaluator["tolerance_percent"] / 100 + evaluator["tolerance"]
            )
            return [("Band minimum", target - delta), ("Band maximum", target + delta)]
        if kind in (
            "SignalMaximumRequirementEvaluator",
            "SignalMinimumRequirementEvaluator",
        ):
            return [(k, evaluator[k]) for k in ("minimum", "maximum") if k in evaluator]
    return []


def draw_checks(
    axis: Axes,
    r: Recording,
    signal: str,
    offset: float,
    requirement: str | None,
    color: str,
    index: int,
) -> None:
    for check in r.checks(requirement):
        limits = bounds(r, check, signal)
        if not limits and not requirement:
            continue
        start, end = r.window(check)
        left = (start if start is not None else r.times[0]) - offset
        right = (end if end is not None else r.times[-1]) - offset
        if start is not None and end is not None:
            axis.axvspan(left, right, color=color, alpha=0.05)
        for label, value in limits:
            axis.hlines(
                value,
                left,
                right,
                color=T.error,
                linestyles="--",
                linewidth=1,
                label=f"R{index} {label} {value:g}",
            )
        e = check["evidence"]
        if check["status"] != "PASS":
            stamp = e.get("first_violation_time_s")
            if stamp is None:
                stamp = e.get("evaluation_time_s")
            if stamp is not None:
                axis.axvline(
                    stamp - offset,
                    color=T.error,
                    lw=1.5,
                    linestyle=":",
                    label=f"R{index} {check['status']} {check['requirement_id']}",
                )


def comparison_figure(
    recordings: list[Recording],
    signals: list[str],
    *,
    align_event: str | None = None,
    requirement: str | None = None,
    event_types: tuple[str, ...] = (),
    static: bool = False,
) -> Figure:
    if not recordings or not signals:
        raise ValueError("Select recordings and at least one numeric signal")
    headers = []
    origins = []
    for i, record in enumerate(recordings, 1):
        origins.append(record.origin(align_event))
        checks = record.checks(requirement)
        issues = [
            c["requirement_id"] + " " + c["status"]
            for c in checks
            if c["status"] != "PASS" or requirement
        ]
        warnings = list(record.warnings)
        for name in signals:
            if np.isnan(record.values(name)[1:]).any():
                warnings.append(f"{name} gaps")
        title = (
            f"R{i}   {record.metadata.get('scenario_id', record.directory.name)}   "
            f"{record.metadata.get('plant_model_id')}   {record.metadata.get('scheduler_preset')}   "
            f"seed {record.metadata.get('sensor_random_seed')}   {record.period_s * 1000:g} ms   "
            f"{record.verdict}"
        )
        headers.append(title)
        if warnings or issues:
            headers.extend(
                textwrap.wrap(
                    "  ·  ".join(warnings + issues), 118, break_on_hyphens=False
                )
            )
    config = differences(recordings)
    if config:
        headers.append("Differences    " + ", ".join(config))
    selected = event_types or (
        "ENGINE_STATE_CHANGED",
        "SENSOR_FAULT_INJECTED",
        "HARD_OVERSPEED_ACTIVATED",
        "AUTOMATIC_FAULT_REQUESTED",
        "SAFETY_FUEL_CUTOFF",
        "START_TIMEOUT_ACTIVATED",
    )
    kinds = sorted(
        {
            e["event_type"]
            for r in recordings
            for e in r.events
            if e["event_type"] in selected or e["severity"] != "INFO"
        }
    )
    header_height = 0.45 + 0.23 * len(headers)
    event_height = max(1.0, len(kinds) * 0.28)
    height = header_height + 3.0 * len(signals) + event_height + 0.7
    if static:
        # A detached figure has no GUI manager or main-thread event loop.
        fig = Figure(figsize=(14, height))
    else:
        import matplotlib.pyplot as plt

        fig = plt.figure(figsize=(14, height))
    axes = fig.subplots(
        len(signals) + 1,
        1,
        sharex=True,
        gridspec_kw={"height_ratios": [3] * len(signals) + [event_height]},
    )
    fig.subplots_adjust(
        left=0.2,
        right=0.75,
        top=1 - header_height / height,
        bottom=0.7 / height,
        hspace=0.43,
    )
    fig.text(
        0.055,
        1 - 0.18 / height,
        "\n".join(headers),
        va="top",
        fontsize=10,
        color=T.text,
        linespacing=1.35,
    )
    timeline = axes[-1]
    for i, (record, offset) in enumerate(zip(recordings, origins), 1):
        color = COLORS[(i - 1) % len(COLORS)]
        for axis, name in zip(axes, signals):
            x, y = record.curve(name, offset)
            trace_color, dashes = ROLES[signal_role(name) if i == 1 else "compared"]
            if i > 2:
                trace_color, dashes = color, (2 + i * 2, 2)
            axis.plot(
                x,
                y,
                color=trace_color,
                linewidth=1.4,
                linestyle=(0, dashes) if dashes else "-",
                marker="." if len(y) < 30 else None,
                label=f"R{i} samples",
            )
            draw_checks(axis, record, name, offset, requirement, color, i)
            axis.set_title(
                signal_label(name),
                loc="left",
                color=T.text,
                fontsize=11,
                fontweight="bold",
            )
        for event in record.events:
            kind = event["event_type"]
            if kind not in kinds:
                continue
            t = float(event["simulation_time_s"]) - offset
            lane = kinds.index(kind) + (i - (len(recordings) + 1) / 2) * 0.7 / len(
                recordings
            )
            timeline.scatter(t, lane, color=color, marker="|", s=65)
    for axis in axes:
        axis.grid(alpha=0.18)
        axis.spines[["top", "right"]].set_visible(False)
    for axis in axes[:-1]:
        axis.legend(
            loc="center left", bbox_to_anchor=(1, 0.5), frameon=False, fontsize=8
        )
    timeline.set_yticks(
        range(len(kinds)), [k.lower().replace("_", " ") for k in kinds], fontsize=8
    )
    timeline.set_ylim(-0.5, max(0.5, len(kinds) - 0.5))
    timeline.set_title("Recorded events", loc="left", color=T.text, fontsize=10)
    timeline.set_xlabel(
        f"Time from {align_event} [s]" if align_event else "Simulation time [s]"
    )
    return plot_style(fig, stacked=False)


def export_plot(figure: Figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        figure.savefig(
            stream,
            format=path.suffix.lstrip(".") or "png",
            dpi=150,
            bbox_inches="tight",
        )
