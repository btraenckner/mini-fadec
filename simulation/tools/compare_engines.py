"""Replay the same speed tests on two JetCat plants and plot the recorded evidence."""

import argparse
import csv
from dataclasses import dataclass, replace
from pathlib import Path

from matplotlib.figure import Figure
from matplotlib.ticker import StrMethodFormatter

from simulation.campaigns.config import CAMPAIGNS
from simulation.campaigns.evidence import inspect_package, read_object
from simulation.campaigns.manager import run_campaign
from simulation.configuration.profiles import (
    JETCAT_P1000_PRO_PROFILE_ID,
    JETCAT_P550_PRO_PROFILE_ID,
)
from simulation.paths import data_root


@dataclass(frozen=True)
class Response:
    directory: Path
    engine: str
    thrust: float
    target: float
    seconds: list[float]
    rpm: list[float]
    checks: dict[str, dict]


def read_response(directory: Path) -> Response:
    """Align the traces to their actual step events. Read verdicts from the controlled matrix."""
    summary = inspect_package(directory)
    if summary["execution"] != "COMPLETED" or summary["verdict"] not in (
        "PASS",
        "FAIL",
    ):
        raise ValueError(f"Comparison requires completed speed tests in {directory}")
    checks = {
        row["requirement"]: row
        for row in summary["matrix"]
        if row["requirement"].startswith("FADEC-SPD-")
    }
    if set(checks) != {"FADEC-SPD-001", "FADEC-SPD-002", "FADEC-SPD-003"} or any(
        row["requirement_verdict"] not in ("PASS", "FAIL") for row in checks.values()
    ):
        raise ValueError(f"Incomplete speed evidence in {directory}")
    step = next(r for r in summary["runs"] if r["scenario_id"] == "SCN-TRANSIENT-001")
    run = directory / step["directory"]
    report = read_object(run / "requirements.json")
    start = next(
        a["execution_time_s"]
        for a in report["action_results"]
        if a["action_id"] == "large_throttle_step"
    )
    target = next(
        r["evidence"]["expected_value"]
        for r in step["results"]
        if r["requirement_id"] == "REQ-TRANSIENT-OVERSHOOT"
    )
    seconds, rpm = [], []
    commands = set()
    with (run / "snapshots.csv").open(newline="") as stream:
        for sample in csv.DictReader(stream):
            elapsed = float(sample["simulation_time_s"]) - start
            if elapsed >= 0:
                seconds.append(elapsed)
                rpm.append(float(sample["validated_rotor_speed_rpm"]))
            # Allow the first control release after the step, then verify the
            # recorded setpoint independently of the resolved acceptance target.
            if elapsed >= 0.1:
                commands.add(float(sample["speed_setpoint_rpm"]))
    if commands != {target}:
        raise ValueError(
            f"Recorded speed command differs from the target in {directory}"
        )
    engine = read_object(run / "metadata.json")["engine_definition"]
    return Response(
        directory,
        engine["display_name"],
        engine["hardware"]["maximum_thrust_n"],
        target,
        seconds,
        rpm,
        checks,
    )


def compare(root: Path) -> tuple[Response, Response]:
    """A completed FAIL is valid evidence. Preserve both original campaign verdicts."""
    campaign = replace(CAMPAIGNS["engine-response"], output=str(root / "campaigns"))
    responses = []
    for profile in (JETCAT_P1000_PRO_PROFILE_ID, JETCAT_P550_PRO_PROFILE_ID):
        result = run_campaign(replace(campaign, engine_profile=profile))
        print(profile, result.summary["verdict"], result.directory, flush=True)
        responses.append(read_response(result.directory))
    large, small = responses
    first, second = (read_object(r.directory / "manifest.json") for r in responses)
    if (
        first["software_configuration"] != second["software_configuration"]
        or first["schedulers"] != second["schedulers"]
        or first["executions"] != second["executions"]
        or first["engine_definition"]["sensors"]
        != second["engine_definition"]["sensors"]
        or first["engine_definition"]["actuators"]
        != second["engine_definition"]["actuators"]
        or large.target != small.target
    ):
        raise ValueError(
            "The controller, test plan, interfaces or command changed between runs"
        )
    return large, small


def comparison_figure(large: Response, small: Response) -> Figure:
    """One landscape page for an engineering review of the fixed software."""
    ink, muted, paper = "#122B35", "#47616A", "#F8FAF9"
    teal, orange = "#00756B", "#BD480F"
    fig = Figure(figsize=(16, 9), facecolor=paper)

    def label(x, y, text, size, color=ink, bold=False):
        fig.text(
            x,
            y,
            text,
            fontsize=size,
            color=color,
            weight="bold" if bold else "normal",
            va="center",
        )

    label(0.05, 0.94, "MINI-FADEC    /    SOFTWARE-IN-THE-LOOP", 13, teal, True)
    label(0.05, 0.86, "One controller, two engine responses", 33, bold=True)
    label(
        0.05,
        0.79,
        f"At 70% throttle, the unchanged P1000-PRO controller commanded {large.target:,.0f} rpm on both plants.",
        17,
    )
    ax = fig.add_axes((0.092, 0.255, 0.475, 0.39), facecolor=paper)
    ax.axhspan(0.98 * large.target, 1.02 * large.target, color="#D9E7EB")
    ax.axhline(large.target, ls="--", color=ink, lw=1.2)
    for response, color in ((large, teal), (small, orange)):
        ax.plot(
            response.seconds, response.rpm, lw=2.2, color=color, label=response.engine
        )
    ax.set_xlim(0, 10)
    ax.set_xlabel(
        "Seconds after the throttle step", fontsize=13, labelpad=10, color=muted
    )
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax.tick_params(length=0, pad=8, labelsize=12, colors=muted)
    ax.grid(axis="y", color="#C8D6D9", lw=0.65)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_visible(False)
    label(0.05, 0.70, "Validated speed (rpm)", 13, bold=True)
    ax.legend(
        loc="center right",
        bbox_to_anchor=(1.03, 1.14),
        ncol=2,
        frameon=False,
        fontsize=12,
        labelcolor="linecolor",
    )
    label(0.615, 0.70, "Speed requirements", 15, bold=True)
    for x, response, color in ((0.615, large, teal), (0.799, small, orange)):
        name = response.engine.removeprefix("JetCat ")
        label(x, 0.645, f"{name} · {response.thrust:,.0f} N", 12.5, color, True)
        for y, (key, title, unit) in zip(
            (0.576, 0.449, 0.322),
            (
                ("FADEC-SPD-001", "Maximum error across throttle sweep", "rpm"),
                ("FADEC-SPD-002", "Settling within 10 seconds", "s"),
                ("FADEC-SPD-003", "Overshoot below 3%", "%"),
            ),
        ):
            if response is large:
                label(x, y, f"{key}    /    {title}", 12, muted)
            row = response.checks[key]
            verdict = row["requirement_verdict"]
            if unit == "s" and verdict == "FAIL":
                value = "Did not settle"
            elif unit == "s":
                value = f"{row['measured']:.2f} s"
            elif unit == "rpm":
                value = f"{row['measured']:,.0f} rpm"
            else:
                value = f"{row['measured']:.2f}{unit}"
            label(x, y - 0.05, f"{verdict}   {value}", 13, bold=True)
    label(
        0.05,
        0.121,
        "The shaded band is ±2% of the command. Speed must stay inside it for 0.5 s within 10 s of the step.",
        14,
    )
    label(
        0.05,
        0.059,
        "PathSim grey-box models   /   ISA sea level   /   Nominal multirate   /   Seed 0   /   Simulated responses with assumed dynamics",
        11.5,
        muted,
    )
    return fig


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=data_root(),
        help="Root for campaigns and comparison PDFs",
    )
    root = parser.parse_args().output
    large, small = compare(root)
    directory = root / "comparisons"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{large.directory.name}.pdf"
    with path.open("xb") as stream:
        comparison_figure(large, small).savefig(stream, format="pdf")
    print(path)


if __name__ == "__main__":
    main()
