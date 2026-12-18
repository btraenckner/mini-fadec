# Mini-FADEC

Mini-FADEC is a Python software-in-the-loop (SIL) environment for learning
small gas turbine control and verifying integrated control software. A
deterministic multi-rate scheduler connects the operating state machine,
speed controller, protection manager, sensor effects, faults and plant.

Two interchangeable plants support different engineering questions.
First-order remains the portable regression reference. The nonlinear
three-state PathSim grey-box plant is the primary candidate for investigating
integrated dynamics, uncertainty and failure response. The same requirements
can fail on that model. Both models lack independent physical validation.

The project has a draft 26-requirement baseline, a controlled catalogue of
24 formal tests, a campaign CLI, replayable evidence packages and a native Qt
workbench. The standard campaign covers 23 executable tests. The remaining
environmental objective is partially automated. A passing selected campaign
makes no claim about unrun tests, other configurations or physical engines.

The longer-term learning goals include embedded C, STM32 software and
hardware-in-the-loop testing. The current verification boundary ends at
simulated sensor and actuator interfaces.

## Get started

Use Python 3.10 in a fresh virtual environment. From the repository root on
macOS or Linux, install the tested dependency versions and run the reference
campaign.

```bash
python3.10 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt -c requirements-lock.txt
python -m pip check
python -m simulation.campaigns list
python -m simulation.campaigns validate standard
python -m simulation.campaigns run standard
```

The final output line gives a new evidence directory. To inspect the newest
standard package and launch the graphical environment on a desktop, use

```bash
package=$(ls -dt artifacts/campaigns/*_standard_* | head -n 1)
python -m simulation.campaigns inspect "$package"
python -m simulation.campaigns report "$package"
python -m simulation.application.workbench --open "$package"
```

For a quick check, run `python -m simulation.campaigns run smoke`.
For an integrated comparison, run `python -m simulation.campaigns run system-pathsim`.
A nonzero exit is meaningful. Review `report.md`, `matrix.csv` and the linked
sample streams for failures, missing evidence and limits on suitability.

## Desktop quick start

The local workbench includes live simulation, test planning, traceability and
recorded signal analysis. After installation, launch either entry point from
the repository root in a graphical desktop session.

```bash
python -m simulation.application.workbench
python -m simulation.application.workbench --campaign smoke
```

![Mini-FADEC live controls, sensor readings and four linked plots](docs/verification/images/live-workspace.png)

For a first verification run, choose **Test campaigns → Run campaign**.
The smoke plan runs two procedures. Open **Evidence → Investigate** to see
the recorded samples, evaluation windows and event log. **Open package**
loads an existing campaign without running it again.

To try the engine independently, choose **Live simulation → Start**. Wait
for **IDLE**, move **Throttle** and watch the linked speed, temperature,
fuel and thrust plots. Use **Record** before the exercise and **Stop rec →
Inspect** afterwards. Pause the live session and finish any recording
before running a campaign.

See the [desktop guide](docs/verification/workbench.md) for fault injection,
navigation, comparisons and shortcuts. The [desktop architecture](docs/architecture/desktop.md)
covers Qt installation, dependency licenses and headless testing.

## Developer workflow

```bash
ruff check .
QT_QPA_PLATFORM=offscreen MPLBACKEND=Agg python -m pytest -q
python -m simulation.scenarios.cli run-all
python -m simulation.examples.live_engine_dashboard
```

The full suite includes experimental sensitivity and development scenarios.
CI uses `-m "not experimental"` for the reference gate, runs a repeated
headless smoke campaign and retains the JUnit and campaign artifacts. Manual
workflow dispatch adds a separate development job. The dependency constraints
capture a tested Python 3.10 environment. Refresh them from a clean environment
after dependency review and rerun both model checks and reference regression.

## Engineering documentation

- [Architecture and signal separation](docs/architecture/simulation_architecture.md)
- [Engine and software configuration](docs/configuration/engine_definition_and_fadec_calibration.md)
  and [public-data profile limitations](docs/configuration/real_engine_profiles.md)
- [PathSim examples](docs/pathsim/overview.md),
  [equations](docs/pathsim/model_equations.md) and
  [model capability matrix](docs/verification/model_suitability.md)
- [Control baseline](docs/requirements/fadec_control_requirements.md),
  [catalogue](docs/verification/test_case_catalog.md) and
  [traceability](docs/verification/requirements_traceability_matrix.md)
- [Campaigns, verdict policy, evidence and replay](docs/verification/campaigns.md)
- [Signal analysis and verification workbench](docs/verification/workbench.md)
- [Starting assessment](docs/verification/initial_assessment.md) and
  [integrated campaign findings](docs/verification/integrated_findings.md)

## Intended use and license

Educational simulation and software verification only. The project provides
no operational engine control, hardware actuation, certification, tool
qualification or evidence of hard real-time performance. Hardware-in-the-loop
integration and physical validation remain future work.

Simulation results do not authorize a hardware test. Physical test equipment
would require separate mechanical protection, independent emergency shutdown
and fire protection. Safety-critical protection must never rely exclusively
on this software.

A project license has not yet been selected.
