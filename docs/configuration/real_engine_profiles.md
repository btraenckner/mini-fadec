# JetCat P1000-PRO data and assumptions

The sole runtime profile is `jetcat-p1000-pro`. The physical definition
`jetcat-p1000-pro-public-greybox@2.0.0` describes part 71157-0000. The
matched controller is `jetcat-p1000-pro-sil@2.0.0`. Both are educational
software-in-the-loop (SIL) configurations. JetCat supplies the public
specifications. This repository supplies the dynamics and controller.

## Source selection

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
