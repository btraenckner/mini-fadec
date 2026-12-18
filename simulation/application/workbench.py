"""Launch the unified Mini-FADEC desktop with a plan or existing package."""

import argparse
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from simulation.application.workbench_model import WorkbenchModel
from simulation.campaigns.config import load_campaign
from simulation.ui.shell import VerificationWorkbench


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mini-FADEC engineering workbench")
    parser.add_argument("--root", type=Path)
    parser.add_argument("--campaign", help="Built-in campaign or JSON plan")
    parser.add_argument("--open", type=Path, help="Verified campaign directory")
    args = parser.parse_args(arguments)
    app = QApplication.instance() or QApplication(["Mini-FADEC"])
    settings = QSettings("Mini-FADEC", "Workbench")
    try:
        campaign = load_campaign(args.campaign or "smoke")
        root = args.root or (
            Path(campaign.output)
            if args.campaign
            else Path(settings.value("root", campaign.output))
        )
        model = WorkbenchModel(root, campaign)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
    window = VerificationWorkbench(model, settings=settings)
    if args.open:
        window.load(args.open)
    elif args.campaign:
        window.go("Test campaigns")
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
