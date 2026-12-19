# Integrated SIL findings from 2026-12-17

## Scope

These observations use the generic reference profile and matching calibration
1.0.0, the draft baseline and catalogue 0.1.0, seed 0 and the scheduler presets
defined by each procedure. The backends are first-order 1.0.0 and PathSim
grey-box 0.2.0 with PathSim 0.24.0. The comparison changes the plant while
leaving the control software, fault path, limits and procedure deadlines in
place. The model coefficients remain development assumptions.

The runs used Python 3.10.4 with local simulation changes on base revision
`5435da8`. Each package includes its own simulation source archive. The
manifest identifies the dirty working tree. Rerun the
[campaign definitions](campaigns.md) to assess a different revision.

| Selection | Execution evidence | Baseline result |
|---|---|---|
| `standard` | 18 completed and passed | 25 PASS, 1 NOT_RUN |
| `system-pathsim` | 10 passed, 2 completed with failures, 5 timed out and 1 failed a required action | 11 PASS, 4 FAIL, 10 INCOMPLETE, 1 NOT_RUN |
| `smoke --repeat 2` | 4 completed and passed | 2 PASS, 24 NOT_RUN |
| `ambient` | 3 synthetic challenges completed and passed | 1 INCOMPLETE, 25 NOT_RUN |
| `pathsim` | 3 development procedures passed | 26 NOT_RUN |
| `latency` | 1 experimental procedure completed with a failure | 26 NOT_RUN |

The final reference and integrated packages have directory suffixes
`standard_07b0d3472b` and `system-pathsim_4a310caa9e`. Replaying all four
smoke executions from the extracted source archive in the same environment
reproduced the check results and byte-identical snapshots, telemetry and
events. The archive comparison excluded wall-clock times and paths.

## Coast-down

On the nonlinear plant, `SCN-NORMAL-001` requested shutdown at 6.901 s.
The first SHUTDOWN snapshot at 6.921 s showed 96,051.62 rpm of plant truth.
At 24.996 s, applied fuel was zero and validated speed was still 7,340 rpm.
The stop threshold is 500 rpm. The procedure timed out at 25 s without OFF.

The [spool equation](../pathsim/model_equations.md#normalized-spool-dynamics)
allows a separate numerical check during unpowered coast-down. With no
starter or combustion torque, normalized speed `n` obeys
`dn/dt = -a n - b n²` with `a = 0.04` and `b = 0.55` for the recorded
configuration. Its solution for elapsed time `t` from speed `n0` is

```text
n(t) = a n0 / ((a + b n0) exp(a t) - b n0)
```

Using `n0 = 96051.62 / 128000` and `t = 18.075 s` predicts 7,386.32 rpm.
The saved plant truth was 7,386.32 rpm. Continuing this equation predicts
about 72.1 s from the first SHUTDOWN sample to 500 rpm. This extrapolation
is a consequence of the assumed loads. It is neither an observed stopping
time nor a physical validation result. The 8 s software objective failed on this configuration. The first-order
reference reached OFF in 7.800 s after the command.

The rapid-reduction and soft-overspeed scenarios also timed out in SHUTDOWN,
as did the two scheduled lifecycle copies. The fault-reset procedure timed
out waiting to issue `reset_when_stopped` at 29.001 s with validated speed
4,470 rpm. That missing precondition cannot establish whether the final
reset would have succeeded. Review `FADEC-OPS-003` and `FADEC-DEC-001`
together with the evidence gaps on related cases.

## Throttle step

`SCN-TRANSIENT-001` and its scheduled copy exposed acceleration and
overshoot failures on the nonlinear plant. For the 0.70 step the independent
schedule target is 101,300 rpm. The table uses the nominal multi-rate run.

| Measure | First-order | PathSim | Acceptance |
|---|---:|---:|---|
| Peak validated speed overshoot | 2.784% | 7.029% | Strictly below 3% within 8 s |
| Peak estimated acceleration | 20,851 rpm/s | 26,007 rpm/s | 20,000 rpm/s plus 2,500 rpm/s evaluation tolerance |
| Settling time | 7.035 s | 7.325 s | At most 10 s including the required dwell |

The nonlinear acceleration peak exceeded the tolerance-adjusted limit by
3,507 rpm/s. The reported engineering margin uses the nominal limit with
tolerance stored separately. `FADEC-ACC-001` and `FADEC-SPD-003` failed.
The combustion temperature-rise cap engaged at about 1.916 s, leaving the
peak EGT objective incomplete. Use the [comparison commands](workbench.md)
to examine the applied input, lagged input, limiter events and validated
speed around the step before assuming a single cause.

### Sensor-noise sensitivity

Two additional `TC-SPD-002` campaigns varied the configured random seed
while retaining the same acquisition and control periods. Each execution
ran all checks in `SCN-TRANSIENT-001`.

| Seed | Reference overshoot | Reference peak acceleration | PathSim overshoot | PathSim peak acceleration |
|---:|---:|---:|---:|---:|
| 0 | 2.784% | 20,851 rpm/s | 7.029% | 26,007 rpm/s |
| 1 | 2.626% | 21,868 rpm/s | 7.947% | 26,225 rpm/s |
| 2 | 2.675% | 19,006 rpm/s | 7.354% | 26,454 rpm/s |

All six runs met the settling criterion. All three nonlinear runs exceeded
both the overshoot and acceleration criteria. This limited sensitivity check
establishes repeatability of the discrepancy across these noise sequences.
It does not estimate a failure probability or a validated uncertainty range.

```bash
python -m simulation.campaigns test TC-SPD-002 --plant first_order --seed 0 --seed 1 --seed 2
python -m simulation.campaigns test TC-SPD-002 --plant pathsim_greybox_v1 --seed 0 --seed 1 --seed 2
```

## Timing and environment

The experimental slow-sensor case recorded a dropout at 5.641 s and cutoff
at 5.661 s. The 20 ms delay exceeded the 10 ms criterion. Nominal acquisition
and validation at 5 ms gave 5 ms in `SCN-FAULT-001`. These are sample and
response observations in logical time. Additional injection phases would
be necessary to characterize the worst case.

The synthetic ambient challenges establish controlled inputs and finite
responses. `FADEC-ENV-001` still lacks independent temperature and pressure
response data, approved operating bounds and a complete critical sweep.

## Follow-up

Review the control and model assumptions separately. Evaluate the sensitivity
of the transient to input lag and spool loads using documented synthetic
variants. Review coast-down and peak temperature against independent data
if available. Repeat the same acceptance tests after each controlled change.
Keep unresolved discrepancies visible in the verification matrix.
