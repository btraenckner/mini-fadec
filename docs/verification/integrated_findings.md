# JetCat P1000-PRO integrated SIL findings

## What changed in Phase 2

The pre-change comparison used commit `90a262e` with
`system-pathsim --profile jetcat-p1000-pro`. The revised configuration
uses `standard` with definition and SIL calibration 2.0.0, PathSim plant
1.0.0, PathSim 0.24.0, seed zero, one repetition and the original scenario
timing. Both runs started cold. This compares the same engine example with
the same control requirements, scenarios and evaluators.

| Observation | Previous JetCat | Revised JetCat |
|---|---:|---:|
| Scenarios passed | 9/18 | 18/18 |
| Requirements passed | 9 | 25 |
| Requirements failed | 6 | 0 |
| Requirements incomplete | 10 | 0 |
| Requirements outside this selection | 1 | 1 |
| Peak validated speed overshoot at 70% demand | 18.667% | 0.677% |
| Normal shutdown to OFF | Timed out | 6.940 s |

The earlier [generic assessment](https://github.com/btraenckner/mini-fadec/blob/90a262e/docs/verification/integrated_findings.md)
used a different profile. Its 7.029% overshoot and its acceleration limits
belong to that earlier configuration.

## Tracing the failures

- **FADEC-OPS-003 and FADEC-DEC-001** depended on reaching a stopped
  condition. The previous drag law produced a long coast-down tail. The
  revised spool balance fits idle and maximum fuel and has low-speed
  drag that vanishes at rest. The normal sequence reached IDLE in 2.341 s
  and OFF 6.940 s after the shutdown request, inside 8 s. The separate
  deceleration case reached OFF in 6.240 s. Reset while turning remains
  rejected. The stopped reset succeeds after recovery.
- **FADEC-SPD-003 and FADEC-ACC-001** exposed the mismatch between the
  old controller, fuel response and shaft load. The scheduled feedforward,
  PI trim and earlier acceleration intervention reduced the transient.
  The step to 48,750 rpm settled in 2.700 s. Peak estimated acceleration
  was 22,794 rpm/s against the JetCat hard setting of 55,000 rpm/s plus
  the pre-existing 2,500 rpm/s evaluator tolerance. The 3% overshoot
  criterion and hard acceleration setting stayed fixed.
- **FADEC-OVS-001 and FADEC-PROT-001** lacked evidence of the required
  constraining limits. The revised nominal response leaves headroom for
  the injected stimuli. The overspeed reduction and concurrent protection
  cases now record actual arbitration. The thermal cap no longer masks
  nominal peak evidence. The 700/720 °C SIL settings stay in effect.

The changes were evaluated together. These observations cannot isolate a
unique physical cause or assign a percentage of the improvement to each
coefficient. The [calibration](../configuration/engine_definition_and_fadec_calibration.md)
and [plant equations](../pathsim/model_equations.md) expose the assumptions.

## Reproduce the comparison

```bash
python -m simulation.campaigns run standard
python -m simulation.campaigns run pathsim
python -m simulation.tools.jetcat_fidelity
python -m simulation.tools.jetcat_fidelity --seed 1
python -m simulation.tools.jetcat_fidelity --seed 42
```

The fidelity command uses the application runtime with 10 ms observations
at static ISA. It requests startup at zero demand, holds for 8 s, steps
to full for 11 s and returns to idle for 11 s. Each row is the mean of
the final second of that stage for seed zero.

| Operating point | Speed (rpm) | Estimated thrust (N) | Estimated flow (mL/min) | EGT (°C) |
|---|---:|---:|---:|---:|
| Idle | 18,869 | 44.38 | 548.9 | 479.8 |
| Full | 61,475 | 1,098.93 | 3,198.0 | 669.8 |
| Returned to idle | 18,819 | 44.15 | 549.4 | 480.1 |

The [2025 endpoints](https://www.jetcat.de/jetcat/2025/250730/DataSheet-P1000-PRO-Versions%20V1.2.pdf#page=1) constrain this fit.
The [2021 transition times](https://www.jetcat.de/jetcat/produkte/pro/JetCat-P1000-BasicTechnicalInformation-2021-16-02.pdf#page=7) are 5 s in each
direction without a stated crossing convention. We measure first entry
within 425 rpm of the target (1% of the 42,500 rpm span). Seeds 0, 1
and 42 reached full in 4.67 s and returned in 4.94, 4.93 and 4.93 s.
No solver guard or model saturation was recorded in these runs. The ±1 s
regression band is a local engineering choice. The separate controlled
settling evaluator includes a dwell. These checks show consistency with
a small set of public data. Independent validation remains open.

## Open evidence

| Selection | Observed outcome | Interpretation |
|---|---|---|
| `standard` | 23 executable tests, 18 shared scenarios, 25 PASS and one NOT_RUN | FADEC-ENV-001 lies outside this selection. |
| `pathsim` | 3/3 development scenarios passed | These provide no additional baseline credit. |
| `ambient` | 3/3 procedures passed, exit 3 | FADEC-ENV-001 remains INCOMPLETE. The inputs propagate, but a validated environmental model, approved corners and a complete critical sweep are missing. |
| `latency` | SCN-SCHED-006 failed, exit 1 | With deliberately slow sampling, cutoff took 20 ms against 10 ms. This experimental timing is outside the standard configuration. |

The most useful further evidence would be independent timestamped speed,
fuel, EGT and thrust traces with measured ambient conditions and documented
sensor lag. Reserve separate operating points for validation. A published
maximum and a nominal transition time cannot determine the off-design
response or justify a physical compliance claim.
