# Mini-FADEC

Mini-FADEC is a Python software-in-the-loop (SIL) environment for learning
small gas turbine control and verifying integrated control software. A
deterministic multi-rate scheduler connects the operating state machine,
speed controller, protection manager, sensor effects, faults and plant.

One PathSim plant interface supports the **JetCat P1000-PRO** (1,100 N)
and **JetCat P550-PRO** (550 N). Both use the same P1000-PRO FADEC software
and calibration. PathSim integrates effective fuel, shaft speed and gas
temperature. [Public JetCat data](docs/configuration/real_engine_profiles.md)
constrain the operating points. The dynamics and controller are engineering
assumptions for simulation. See [Phase 2 results](docs/verification/integrated_findings.md)
for the previous failures, measured response and remaining gaps.

The project has a draft 26-requirement baseline, a controlled catalogue of
24 formal tests, a campaign CLI, replayable evidence packages and a native Qt
workbench. The standard campaign covers 23 executable tests. The remaining
environmental objective is partially automated. A passing selected campaign
makes no claim about unrun tests, other configurations or physical engines.

The longer-term learning goals include embedded C, STM32 software and
hardware-in-the-loop testing. The current verification boundary ends at
simulated sensor and actuator interfaces.

## Compare the two engines

Run `python -m simulation.tools.compare_engines` in the project environment.
It executes the same throttle sweep and 70% step on both plants, checks the
recorded controller configuration and writes a [one-page comparison](docs/verification/engine_comparison.md)
under `~/Mini-FADEC Data/comparisons/`. Both original campaign packages
remain available in the workbench. The smaller plant deliberately uses the
larger engine's calibration so its speed requirement failures are visible.

## Get started

Use Python 3.10 in a fresh virtual environment. From the repository root on
macOS or Linux, install the tested dependency versions and run the JetCat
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

The last line gives the evidence directory. By default, data stays outside
the checkout in `~/Mini-FADEC Data/`. Set `MINI_FADEC_DATA_DIR` before
launch to change the base directory. Campaign packages go in `campaigns/`,
individual recordings in `runs/` and example plots in `plots/examples/`.
Existing packages can be opened in place with **Open package**.

To inspect the newest standard package and open it on a desktop, run

```bash
data="${MINI_FADEC_DATA_DIR:-$HOME/Mini-FADEC Data}"
package=$(ls -dt "$data"/campaigns/*_standard_* | head -n 1)
python -m simulation.campaigns inspect "$package"
python -m simulation.campaigns report "$package"
python -m simulation.application.workbench --open "$package"
```

For a quick check, run `python -m simulation.campaigns run smoke`.
Run `python -m simulation.tools.jetcat_fidelity` to measure idle, full power
and the return to idle without saving a package.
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

- **Requirements** lets you search statements, acceptance criteria, tests
  and evaluator IDs. Select a row to inspect evidence or follow a linked test.
- **Test cases** lets you check several tests across filters. Enter an
  optional campaign ID, choose **Plan 2 tests** for a pair, review the
  scenarios and select **Run campaign**. **Save JSON** preserves the plan.
- **Live simulation → Engine setup → Engine profile** swaps the JetCat plant.
  You can change engine and timing while OFF in manual mode with recording
  stopped. Use **Record**
  and **Start**, then adjust **Throttle** after **IDLE**. **Sensor faults**
  lets you inject RPM and EGT failures and simulate a fuel delivery loss.
  Use **Stop rec → Inspect** to review samples. Pause the live session and
  finish recording before starting a campaign.
- **Restart sim** beside **Pause/Resume** starts a fresh, paused simulation
  at 0 s. It saves any active recording and keeps the selected timing.
  **Reset FADEC** requests a fault reset within the current run.

See the [desktop guide](docs/verification/workbench.md) for fault injection,
navigation, comparisons and shortcuts. The [desktop architecture](docs/architecture/desktop.md)
covers Qt installation, dependency licenses and headless testing.

## Edit and run a test case

Each of the 24 catalogue entries has a runnable Python file in
[simulation/test_cases](simulation/test_cases/README.md). In the workbench,
select **Test cases → View script → Copy path** to locate the file in your IDE.
Start with [the throttle step](simulation/test_cases/tc_spd_002.py) or
[the RPM sensor dropout](simulation/test_cases/tc_sens_002.py).

```bash
python simulation/test_cases/tc_spd_002.py
python simulation/test_cases/tc_sens_002.py
```

Save your edits and rerun the file, or restart the workbench before running
a campaign. Both use the same commands, automatic checks and evidence format.
Some cases share a recording. The [script guide](simulation/test_cases/README.md)
shows which files control the manoeuvre and which define its checks.

## Developer workflow

```bash
ruff check .
QT_QPA_PLATFORM=offscreen MPLBACKEND=Agg python -m pytest -q
python -m simulation.scenarios.cli run-all
python -m simulation.examples.live_engine_dashboard
```

CI runs the integrated JetCat campaign, three plant checks, a repeated
headless smoke campaign and the nonexperimental tests. The runner keeps
only JUnit XML for seven days. Manual workflow dispatch adds the slow-sensor
test and a partial environmental assessment. Use the full local test command
above to include the experimental regression. The dependency constraints
capture a tested Python 3.10 environment.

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
