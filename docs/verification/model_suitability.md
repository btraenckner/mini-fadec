# Model verification and suitability

**Model verification** asks whether the solver, equations, reset and interfaces
behave as specified. **Physical validation** asks how closely outputs reproduce
independent measurements over a defined domain. No independent transient or
environmental data are available here. **Suitability** asks whether a particular
software objective can be observed and judged with this model and stimulus.
The following scope applies to educational software-in-the-loop (SIL) only.

The [JetCat data record](../configuration/real_engine_profiles.md) identifies
the published endpoints and the assumptions used for interpolation,
dynamics, software settings and sensor response.

## Model capability matrix

The campaign matrix joins the [controlled test catalogue](test_case_catalog.md)
and baseline IDs to the per-case objectives in
`simulation/verification/suitability.py`. Each domain below covers the
corresponding `FADEC-<domain>-*` and `TC-<domain>-*` entries in that join.

| Domains | Required observation | JetCat PathSim capability |
|---|---|---|
| OPS, START | Mode sequence, ignition, delivery loss, coast-down | Nonlinear spool, starter and ignition support |
| SPD, ACC, DEC | Scheduled speed, settling, acceleration and slew | Closed-loop sensitivity to fuel lag and inertia |
| ACT, PROT, OVS | Actuator interface and arbitration | Commands and lagged input, no independent trip hardware |
| SENS, SCH | Validated fault response and task releases | Shared software interfaces and solver clock checks |
| EGT | Temperature monitoring, injected readings and peak truth | Assumed thermal response. A capped peak cannot close the peak objective. |
| ENV | Controlled inputs and physical response | Ambient thermal offset and bounded pressure correction only. Physical objective open. |

## Numerical and experimental scope

- The [nonlinear plant](../pathsim/model_equations.md) advances the three
  states with fixed-step RK4. The intended configuration uses a 1 ms plant
  period, a cold OFF start, normalized commands and positive pressure.
- `tests/verification/test_model_suitability.py` checks reset repeatability,
  isolated fuel and thermal lags, constant starter acceleration and unpowered
  coast-down against independent quadrature. These checks cover selected
  smooth cases. Switching behavior needs separate convergence studies.
- `tests/integration/test_jetcat_fidelity.py` checks the ISA operating points
  and approximate transition times. See [integrated findings](integrated_findings.md).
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
