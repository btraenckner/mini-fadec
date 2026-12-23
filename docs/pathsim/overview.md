# PathSim in Mini-FADEC

Mini-FADEC uses PathSim 0.24.0 to integrate a single three-state
[JetCat grey-box model](model_equations.md). Its two parameter sets represent
the P1000-PRO and the P550-PRO. The workbench, test runner and command-line
applications share the same integration code.

PathSim models only physical response. The Mini-FADEC deterministic scheduler
remains the sole time authority and continues to execute the state machine,
sensor sampling and fault injection, validation, controller, protection
manager, actuator hold, snapshots, telemetry, scenarios, and dashboard. At one
plant release, the held `ActuatorCommand` is passed to the selected plant, the
plant advances exactly one plant period, and simulated sensors subsequently
sample the new engine truth. PathSim never runs a second application loop.

The production boundary is under `simulation/plants/`:

- `interfaces.py` defines the project-owned `EnginePlant` protocol.
- `factory.py` constructs the registered `pathsim_greybox_v1` plant.
- `pathsim_greybox/` contains the configuration, equations and solver adapter.

See the [public inputs and assumptions](../configuration/real_engine_profiles.md)
and [capability matrix](../verification/model_suitability.md). Run
`python -m simulation.campaigns run pathsim` for isolated plant checks or
`python -m simulation.campaigns run standard` for integrated verification.
`python -m simulation.tools.jetcat_fidelity` prints the
[ISA step comparison](../verification/integrated_findings.md) as JSON.

## Setup and examples

Install the existing development environment, including the exact PathSim pin:

```bash
python -m pip install -r requirements-dev.txt -c requirements-lock.txt
```

Run the learning examples from the repository root:

```bash
python -m simulation.examples.pathsim.01_minimal_ode
python -m simulation.examples.pathsim.02_greybox_open_loop
python -m simulation.examples.pathsim.03_compare_plant_models
```

The plotting examples write to `~/Mini-FADEC Data/plots/examples/pathsim/`
by default. The third compares ISA sea level with an 80 kPa pressure input
using the same JetCat model. Only estimated thrust changes with pressure.

List or run PathSim scenarios with the shared scenario CLI:

```bash
python -m simulation.scenarios.cli plants
python -m simulation.scenarios.cli run SCN-PLANT-PS-001 \
  --plant pathsim_greybox_v1
```

In **Live simulation**, use **Engine setup → Engine profile** to swap
engines while OFF in manual mode with recording stopped. **Details** shows
the live solver values. See the [fixed-controller experiment](../verification/engine_comparison.md).
