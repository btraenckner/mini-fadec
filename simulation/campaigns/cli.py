"""Headless interface to the same campaign services as the workbench."""

import argparse
import json
import signal
import sys
from dataclasses import asdict, replace
from pathlib import Path
from threading import Event

from simulation.campaigns.config import CAMPAIGNS, groups, load_campaign, validate
from simulation.campaigns.evidence import inspect_package, render_report
from simulation.campaigns.manager import Progress, run_campaign
from simulation.configuration.profiles import list_engine_profiles
from simulation.plants.types import PlantModelKind
from simulation.verification.test_cases import fadec_test_case_catalog


def _progress(p: Progress) -> None:
    if p.run.execution != "RUNNING" or p.time_s == 0 or sys.stderr.isatty():
        marker = "\r" if p.run.execution == "RUNNING" and sys.stderr.isatty() else "\n"
        print(
            f"[{p.index}/{p.total}] {p.run.scenario_id} {p.time_s:.3f}s "
            f"{p.run.execution} {p.run.verdict} {p.run.diagnostic}",
            file=sys.stderr,
            end=marker,
            flush=True,
        )


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mini-FADEC SIL campaigns")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    commands.add_parser("tests")
    commands.add_parser("show").add_argument("campaign")
    for name in ("validate", "run", "test"):
        sub = commands.add_parser(name)
        sub.add_argument(
            "selection", help="TC identifier" if name == "test" else "Name or JSON file"
        )
        sub.add_argument("--plant", choices=[m.value for m in PlantModelKind])
        sub.add_argument("--profile", dest="engine_profile")
        sub.add_argument("--scheduler", dest="scheduler_preset")
        sub.add_argument("--software", dest="software_configuration")
        sub.add_argument("--repeat", type=int, dest="repetitions")
        sub.add_argument("--seed", type=int, action="append", dest="seeds")
        sub.add_argument("--output")
    for name in ("inspect", "report"):
        sub = commands.add_parser(name)
        sub.add_argument("directory", type=Path)
        if name == "report":
            sub.add_argument("--output", type=Path)
        else:
            sub.add_argument("--json", action="store_true")
    args = parser.parse_args(arguments)
    try:
        if args.command == "list":
            for c in CAMPAIGNS.values():
                print(c.campaign_id, c.plant, c.description)
            print("Profiles", ", ".join(p.profile_id for p in list_engine_profiles()))
            print("Groups", ", ".join(groups()))
            return 0
        if args.command == "tests":
            for case in fadec_test_case_catalog().test_cases:
                print(
                    case.test_case_id,
                    case.title,
                    case.implementation_status.value,
                    ", ".join(case.linked_requirement_ids),
                )
            return 0
        if args.command == "show":
            print(json.dumps(asdict(load_campaign(args.campaign)), indent=2))
            return 0
        if args.command in ("report", "inspect"):
            summary = inspect_package(args.directory)
            if args.command == "report":
                report = render_report(summary)
                if args.output:
                    # Preserve evidence links when exporting outside the package.
                    report = report.replace(
                        "](", f"]({args.directory.resolve().as_uri()}/"
                    )
                    with args.output.open("x", encoding="utf-8") as file:
                        file.write(report)
                else:
                    print(report)
            elif args.json:
                print(json.dumps(summary, indent=2))
            else:
                print(summary["campaign_id"], summary["execution"], summary["verdict"])
                print(summary["coverage"])
                for req in summary["requirements"]:
                    print(req["requirement"], req["verdict"], req["gap"])
            return 0
        if args.command == "test":
            case = fadec_test_case_catalog().test_case(args.selection)
            campaign = replace(
                CAMPAIGNS["standard"],
                campaign_id=case.test_case_id,
                description=case.title,
                test_cases=(args.selection,),
                scenario_groups=(),
            )
        else:
            campaign = load_campaign(args.selection)
        if args.seeds:
            args.seeds = tuple(args.seeds)
        campaign = replace(
            campaign,
            **{
                k: v
                for k, v in vars(args).items()
                if k not in ("command", "selection") and v is not None
            },
        )
        if args.command == "validate":
            plan = validate(campaign)
            print(
                f"{plan.campaign.campaign_id} valid, {len(plan.tests)} formal tests, "
                f"{len(plan.executions)} executions, {plan.campaign.software_configuration}"
            )
            return 0
        cancel = Event()
        previous = signal.signal(signal.SIGINT, lambda *_: cancel.set())
        try:
            result = run_campaign(campaign, cancel=cancel, progress=_progress)
        finally:
            signal.signal(signal.SIGINT, previous)
        print(
            result.summary["execution"],
            result.summary["verdict"],
            result.summary["coverage"],
        )
        print(result.directory)
        return result.exit_code
    except (KeyError, ValueError, OSError, TypeError, RuntimeError) as error:
        print(f"ERROR {error}", file=sys.stderr)
        return 2
