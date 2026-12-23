# JetCat plant data and assumptions

The default profile is `jetcat-p1000-pro`. The physical definition
`jetcat-p1000-pro-public-greybox@2.0.0` describes part 71157-0000. The
matched controller is `jetcat-p1000-pro-sil@2.0.0`. Both are educational
software-in-the-loop (SIL) configurations. JetCat supplies the public
specifications. This repository supplies the dynamics and controller.

## P550-PRO comparison plant

The [JetCat P550-PRO datasheet, V1.1, February 2023, p. 1](https://www.jetcat.de/jetcat/anleitungen/P550-PRO-Datasheet.pdf#page=1)
gives the ISA anchors for `jetcat-p550-pro-public-greybox@1.0.0`.
The smaller engine has a 175 mm diameter and a mass of 4.9 kg.

| Quantity | Idle | Maximum |
|---|---:|---:|
| Shaft speed | 26,000 rpm | 83,000 rpm |
| Static thrust | 28 N | 550 N |
| Volumetric fuel flow | 300 mL/min | 1,650 mL/min |

The P550 uses the same differential equations and actuator and sensor
interfaces. Its two steady fuel points determine compressor and friction
loads. The thrust table uses ten equal thrust intervals with knots spaced
linearly in speed cubed between the published endpoints. This is an
assumption about intermediate thrust. The published EGT range is 480–750 °C.
The transient speed ceiling in the SIL definition is set to the published
maximum without an extra allowance. No transient rating is inferred.

Normalized inertia, start and combustion dynamics, thermal response, fuel
lag and the 700/720 °C SIL protection settings are shared assumptions.
The measurement and validation ceilings of the P1000 test setup are
70,000 and 68,000 rpm. They cannot cover the full P550 speed range.
This [controlled mismatch](../verification/engine_comparison.md) tests the
existing software. Physical P550 response and ECU behavior remain unverified.

## P1000-PRO source selection

The [July 2025 JetCat datasheet, V1.2, p. 1](https://www.jetcat.de/jetcat/2025/250730/DataSheet-P1000-PRO-Versions%20V1.2.pdf#page=1)
gives the following endpoints and range. The static comparison uses ISA
sea level at 15 °C, 101,325 Pa and zero forward speed, following the
[2021 technical information, p. 7](https://www.jetcat.de/jetcat/produkte/pro/JetCat-P1000-BasicTechnicalInformation-2021-16-02.pdf#page=7).

| Quantity | Idle | Maximum |
|---|---:|---:|
| Shaft speed | 19,000 rpm | 61,500 rpm |
| Static thrust | 45 N | 1,100 N |
| Volumetric fuel flow | 550 mL/min | 3,200 mL/min |

V1.2 gives an EGT **range** of 480–750 °C and specific fuel consumption
of 0.136 kg/(N h). It supplies no temperature versus load curve. The
[manufacturer product page](https://www.jetcat.de/en/productdetails/produkte/jetcat/produkte/Professionell/P1000) and older material differ on
some quantities. For example, the product page lists 2,900 mL/min maximum
flow, 480–720 °C and 0.127 kg/(N h). The dated V1.2 sheet takes precedence
for these fields. Power supply, interfaces and equipment descriptions
are context only. The model uses volumetric flow directly and makes no
density conversion from SFC.

The [2021 technical information, pp. 7–9](https://www.jetcat.de/jetcat/produkte/pro/JetCat-P1000-BasicTechnicalInformation-2021-16-02.pdf#page=7)
adds nominal five-second speed changes in both directions and a plotted
relationship between thrust percentage and RPM. These give approximate
constraints across document revisions. The current endpoint data take
precedence over the older graph. No digitized manufacturer time history,
compressor map, transient EGT series or proprietary ECU calibration is used.

## Interpretation and uncertainty

| Model behavior | Basis and remaining uncertainty |
|---|---|
| Spool and fuel | Two equilibrium constraints determine two load coefficients. A fuel lag of 0.15 s, the low-speed drag shape and normalized inertia tune the transition scale. These parameters cannot be identified uniquely from the public data. |
| Part-load thrust | Approximate readings from the 2021 graph supply interior knots. The assumption that 0–100% spans idle to maximum thrust introduces uncertainty, especially near idle. |
| Temperature | The chosen curve gives about 480 °C at idle and 670 °C at full demand in ISA. The 0.7 s lag and cooling term are assumed. 750 °C is a published range endpoint, with no specified duty point. |
| Control and protection | Speed tracking, startup, validation, faults, fuel slew and the 700/720 °C intervention/cutoff settings are software design choices. No limits are inferred for operating a real engine. |
| Environment | Ambient temperature offsets equilibrium EGT. A bounded pressure multiplier changes indicated thrust. Airflow, compressor surge, flight speed, altitude derating and generator load dynamics are outside the model. |

See the [equations and fit](../pathsim/model_equations.md) and
[repeatable comparison](../verification/integrated_findings.md).
Agreement with the points used for fitting is an internal consistency
check. Independent bench data would be needed for physical validation.
