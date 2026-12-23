# Engine definition and FADEC calibration

The workbench, CLI, scenario runner and headless applications support
`jetcat-p1000-pro` and `jetcat-p550-pro`. Both use `pathsim_greybox_v1`
and the unchanged `jetcat-p1000-pro-sil@2.0.0` calibration.
Use `get_engine_profile("jetcat-p1000-pro")` for a fresh immutable pair.
`EngineDefinition` stores hardware metadata, provenance, physical
parameters, sensor behavior, actuator interfaces and the assumed SIL
operating envelope. `FadecCalibration` stores the speed schedule, PI
parameters, startup thresholds, validation and protection settings.

`validate_engine_fadec_compatibility` checks the target engine ID, speed and
temperature limits, sensor and validator coverage, actuator ranges, ignition
thresholds and agreement between physical anchors and the plant. Inconsistent
definitions fail before startup. The [data record](real_engine_profiles.md)
explains the public inputs. The [model](../pathsim/model_equations.md)
uses three continuous states.

The P550 profile explicitly requests one negative SIL test. The strict
compatibility check still rejects the raw P550/P1000 pair. The SIL wrapper
permits only the exact registered definition and calibration with all three
expected findings. The calibration targets the P1000, schedules 19,000 rpm
at idle instead of 26,000, and enables ignition at 6,000 rpm before the
modelled P550 light-off threshold of 6,225 rpm. Any additional mismatch
or modified configuration is rejected. The workbench and saved evidence
identify this pairing as comparison only.

## Controller 2.0.0

For clamped demand `u` in [0, 1], the speed schedule remains linear.
The normalized fuel schedule approximates the steady load at idle, half
demand and maximum. It uses only the demand and calibration. The PI
loop receives validated measurements.

```text
target_rpm = 19000 + 42500 u
b = 550 / 3200
feedforward = b + (1 - b) u - 0.43143 u (1 - u)
error = target_rpm - validated_rpm
fuel_request = clamp(feedforward + 0.000021 error + 0.000008 integral(error), 0, 1)
```

The quadratic coefficient is four times the difference between the linear
midpoint fuel and the fitted equilibrium load at 40,250 rpm. The integral
trims sustained errors within ±4,000 rpm. It holds outside this band and
when the error would drive the controller farther into saturation. This
avoids accumulating a large correction while the spool accelerates. The
protection manager still arbitrates the final applied fuel.

| SIL setting | Value | Purpose |
|---|---|---|
| Ignition, self-sustaining, stopped | 6,000 / 16,000 / 500 rpm | Supervisory transition thresholds |
| Start command and light-off threshold | 0.25 and 400 °C | Synthetic start sequence |
| Estimated acceleration filter | 0.08 s | Smooth the validated derivative |
| Soft and hard acceleration | 12,000 / 55,000 rpm/s | Start restricting fuel before the hard threshold. The old soft knee of 35,000 rpm/s missed the controlled step. |
| Maximum normal fuel decrease | 0.4 per second | Slew bound bypassed for cutoff |
| EGT intervention and cutoff | 700 / 720 °C | Software values independent of the published EGT range |
| Soft and hard overspeed | 103% / 108% of 61,500 rpm | Reduction and hard cutoff |

These are simulation parameters. They have no status as JetCat ECU values.
The [integrated findings](../verification/integrated_findings.md) show how
to reproduce the step comparison and review the limits.

## Traceability and migration

The versioned definition and calibration, sensor seed, solver and scheduler
are serialized into recordings. The test catalogue is now `0.3.0` to reflect
the second comparison profile. The requirements baseline remains
`0.1.0`. Use **Open package** for earlier evidence. Old packages keep their
recorded identity and verdicts. For a new campaign, recreate the selection
with the current catalogue. Unknown and retired identifiers are rejected.
For an exact historical replay use the archived source and configuration
from that package in a separate environment.
