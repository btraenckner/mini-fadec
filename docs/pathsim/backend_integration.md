# PathSim backend integration

## Stable plant boundary

Application code depends on the runtime-checkable `EnginePlant` protocol. A
plant exposes stable identity, current `EngineState`, `reset`, one-interval
`step`, immutable `PlantDiagnostics`, and fresh JSON-serializable metadata. No
PathSim block, solver, register, or simulation object crosses this boundary.

`PlantSelectionConfig` holds one immutable `PathSimGreyBoxConfig`.
The sole persistence ID is `pathsim_greybox_v1`. The factory rejects
retired or unknown IDs. Older recordings remain readable with their
original model IDs and version metadata.

## PathSim adapter and one-step execution

Only `simulation/plants/pathsim_greybox/adapter.py` owns production PathSim
objects and version-sensitive calls. It constructs one vector-valued
`DynamicalSystem`, one `Simulation`, and classical `pathsim.solvers.RK4`.

PathSim 0.24.0 exposes the supported non-deprecated API:

```python
simulation.timestep(dt_s, adaptive=False)
```

`Simulation.step` is a backward-compatibility wrapper and is intentionally not
used. `Simulation.run` is never called by the plant. If configured, an integer
number of fixed internal substeps must divide the scheduler interval exactly.
After every substep, documented state-domain guards are applied and extracted
into project-owned immutable types.

The adapter maps any construction/integration exception to
`PlantSimulationError`. The model adds current time, states, and held inputs.
An integration failure ends the affected execution.

## Scheduler ownership and synchronization

The central deterministic scheduler calls the plant task once per release
with the held post-protection actuator command and exact task period. The plant
advances only that interval. The adapter checks each RK4 substep against its
requested duration before correcting the clock. A stalled, non-finite or
incorrect advance raises `PlantSimulationError`.

Repeatedly adding 0.001 s to a floating-point clock used to accumulate enough
roundoff to trigger a false mismatch near 96.45 s. The adapter now carries
the lost fraction into the next interval with compensated summation. The
RK4 step size stays fixed. The coordinator independently compares the plant
clock with integer scheduler time after every plant release.

The controller, protection manager, state machine, and sensor validation remain
outside the plant. Sensor models continue to consume engine truth only after a
plant execution, while operational feedback reaches the FADEC only through
validated sensor data.

## Reset and failure behavior

PathSim reset rebuilds the small simulation graph, restoring continuous initial
conditions, time zero, RK4 state, inputs, output cache, integration status, and
all counters. It does not reset any FADEC component. A complete application
replacement resets plant, sensors, controller, state machine, scheduler, and
held commands separately.

The service permits plant selection only while the engine is OFF and recording
is inactive. A successful selection creates a fresh coordinator. A production
plant error finalizes an active recording as incomplete, fails a scenario with
the diagnostic reason, or stops dashboard advancement and displays the error.
The [Restart sim action](../verification/workbench.md#restart-the-live-simulation)
rebuilds the runtime because a failed release can leave a partially executed tick.

## Diagnostics and artifacts

Every snapshot includes plant ID, display name, model version, plant time, and
plant call count. A typed optional PathSim diagnostics object contains the
three states, combustion effectiveness, torque/load terms, equilibrium
temperature, solver steps/evaluations and PathSim version. Metadata stores
static configuration, initial conditions, solver settings, versions,
assumptions and limitations. Historical telemetry keeps its original schema.

## Dashboard and scenarios

The dashboard selects the physical JetCat engine separately from the common
PathSim backend. Change engines while OFF with recording stopped. Both
profiles use the same FADEC calibration. Each scenario uses the selected
plant parameters, including the PathSim development procedures.
The three `pathsim` development checks remain separate from the integrated
`standard` campaign. `system-pathsim` is retained for existing scripts
and uses the same regression procedures as `standard`.

The adapter retains the first solver time for each guard and saturation
until reset. The runner reads final plant diagnostics to cover releases
after the last snapshot.
See [model validity and evidence](model_equations.md#guard-evidence).
