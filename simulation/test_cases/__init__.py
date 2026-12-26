"""Editable SIL test cases. Run a case with python -m simulation.test_cases.tc_spd_002."""

from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent

# The scenario library is built once per process. Keep the matching sources for
# the workbench and its evidence packages even if an editor saves a later change.
SCRIPT_SOURCES = {
    path.name: path.read_bytes()
    for path in sorted(SCRIPT_DIR.glob("*.py"))
    if path.is_file() and not path.is_symlink()
}


def script_name(test_id: str) -> str | None:
    """Resolve only local case files, including when reviewing an external package."""
    name = test_id.lower().replace("-", "_") + ".py"
    return name if name.startswith("tc_") and name in SCRIPT_SOURCES else None
