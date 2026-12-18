# Model verification and suitability

**Model verification** asks whether the solver, equations, reset and interfaces
behave as specified. **Physical validation** asks how closely outputs reproduce
independent measurements over a defined domain. No independent transient or
environmental data are available here. **Suitability** asks whether a particular
software objective can be observed and judged with this model and stimulus.
The following scope applies to educational software-in-the-loop (SIL) only.

The generic reference is the portable configuration. Its gains, time constants,
noise, thresholds and normalized loads are development assumptions. The
[public-data profiles](../configuration/real_engine_profiles.md) retain their
source distinctions, including the provisional B300F proxy for B350STG.
Published specifications do not independently validate dynamic behaviour.

## Model capability matrix

The campaign matrix joins the [controlled test catalogue](test_case_catalog.md)
and baseline IDs to the per-case objectives in
`simulation/verification/suitability.py`. Each domain below covers the
corresponding `FADEC-<domain>-*` and `TC-<domain>-*` entries in that join.

| Domains | Required observation | First-order | Three-state PathSim |
|---|---|---|---|
| OPS, START | Mode sequence, ignition, delivery loss, coast-down | Switched exponential response | Nonlinear spool, starter and ignition support |
| SPD, ACC, DEC | Scheduled speed, settling, acceleration and slew | Reference regression | Candidate for closed-loop sensitivity to lag and inertia |
| ACT, PROT, OVS | Actuator interface, arbitration and validated fault stimulus | Commands only | Commands and lagged input, no independent trip hardware |
| SENS, SCH | Fault path, validated values, deterministic task releases | Shared software interfaces | Same interfaces and solver clock checks |
| EGT | Temperature monitoring, synthetic over-temperature and peak truth | Assumed thermal lag | Bounded heating, capped peaks cannot close the peak objective |
| ENV | Controlled challenges and physical environmental response | Inputs recorded, no ambient response | Ambient thermal offset and bounded pressure correction only. Physical objective open on both |

## Numerical and experimental scope

- First-order uses forward Euler with rotor speed followed by EGT, switched
  targets, and algebraic thrust and flow. Its normalized operating-point map
  saturates below idle and above maximum. It has no separate actuator state.
- The [nonlinear candidate](../pathsim/model_equations.md) has only effective
  fuel, normalized speed and EGT. RK4 advances exactly the scheduled interval
  with fixed subdivisions. The default 1 ms plant release, cold OFF start,
  held normalized commands in [0,1] and configured state limits define the
  intended numerical use. Positive pressure is required. Challenge points
  are specified in the catalogue. No continuous physical envelope is inferred.
- Tests in `tests/verification/test_model_suitability.py` compare both interface
  histories after reset. Independent references use the exact Euler recurrence
  and continuous starter lag, and isolated analytical fuel and thermal lags
  with no ignition. The unpowered nonlinear spool also has a
  [closed-form reference](integrated_findings.md#coast-down). Refinement
  checks local numerical assumptions in these
  smooth cases. Switching, stiffness and other parameter sets need separate
  convergence studies. Cross-backend or seeded differences indicate sensitivity,
  without establishing a physical uncertainty distribution.
- A numerical guard latches its first time until reset, including intermediate
  RK stages, derivative suppression, equilibrium floor and post-step clipping.
  Cold initialization outside the temperature domain is rejected. Physical
  command saturation, algebraic pressure correction and the assumed combustion
  rise cap are recorded separately. The cap can conceal a thermal excursion.
  Retain observed failures even when evidence is invalid.
- Unsupported objectives include calibrated thrust or fuel consumption,
  compressor stability, relight or flameout physics, material temperature,
  environmental validation, real hardware interfaces, worst-case execution
  times and certification. Logical scheduler determinism is the timing claim.
