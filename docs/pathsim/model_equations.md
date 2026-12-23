# JetCat grey-box equations

The values below describe the P1000-PRO baseline. The [P550-PRO parameter
set](../configuration/real_engine_profiles.md#p550-pro-comparison-plant)
uses the same equations with 1,650 mL/min and 83,000 rpm as its
normalization constants, a separate thrust map and refitted load coefficients.

The plant has three continuous states. `f` is effective fuel divided by
3,200 mL/min, `n` is shaft speed divided by 61,500 rpm, and `T` is gas
temperature in °C. Time is in seconds. The scheduler holds the actuator
command over each integration interval. The plant receives no engine mode,
speed setpoint, sensor fault, future action or requirement verdict.

[Public data and limitations](../configuration/real_engine_profiles.md)
identify the sources. The coefficients below specify the default
`PathSimGreyBoxConfig`. They are a reduced-order fit for simulation.

## Fuel and combustion

Set `q` to the protected fuel command bounded to [0, 1] when delivery is
enabled, and zero otherwise.

```text
df/dt = (q - f) / 0.15
estimated flow = 3200 f    [mL/min]
```

There is no idle offset in the flow estimate. With delivery off, the lagged
state decays and combustion support disappears immediately. This is a
simplified isolation assumption. The flow estimate is a lag state and
does not measure leakage or residual burning.

Combustion effectiveness `η` is zero when fuel is disabled, `f ≤ 0` or
`n < 0.075`. Otherwise use the larger of ignition support (0.95 when
commanded, zero otherwise) and a cubic smoothstep `x²(3 − 2x)` with
`x = clamp((n − 0.075) / (0.26 − 0.075), 0, 1)`. This approximates
light-off and sustained combustion without a flame or relight model.

## Shaft balance

```text
1.5 dn/dt = 0.19 starter + η f - c n² - a n / (n + k)
k = 0.02
a = 0.09038188302143771
c = 0.9113903107632964
```

`starter` is 0 or 1. Negative intermediate speeds use zero for the loads.
The load terms represent speed-dependent compressor work and smooth
bearing drag. The latter vanishes at rest. The coefficients are normalized
and the inertia scale is dimensionless. They are unrelated to measured
shaft torque or rotor mass moments.

With starter off and `η = 1` the two [2025 ISA anchors](https://www.jetcat.de/jetcat/2025/250730/DataSheet-P1000-PRO-Versions%20V1.2.pdf#page=1)
must have zero net drive. Write `r = 19000/61500` and `b = 550/3200`.
Solving both equations gives

```text
a = (b - r²) / (r / (r + k) - r² / (1 + k))
c = 1 - a / (1 + k)
```

During unpowered coast-down, integrate `1.5 / (c n² + a n/(n+k))`
from the lower speed to the upper speed to check elapsed time independently.
The integration test uses midpoint quadrature. Near standstill the drag is
linear, so stopped state detection uses the software's 500 rpm threshold.

## Thermal response

```text
rise = min(η (453 + 218 f + 74 f²), 765)
T_eq = max(-80, T_ambient + rise - η 90 n)
dT/dt = (T_eq - T) / 0.7
```

The polynomial and cooling term are assumed. The nominal full-combustion
rise reaches 745 °C before speed cooling. The cap is a numerical model
limit. Independent checks use the transient SIL envelope of 720 °C. A
capped peak cannot establish a passing thermal result.

## Thrust

The [2021 plot on p. 9](https://www.jetcat.de/jetcat/produkte/pro/JetCat-P1000-BasicTechnicalInformation-2021-16-02.pdf#page=9)
provides the approximate interior speeds below, read by eye from the RPM
curve. The endpoints use the newer specification. Each knot advances by
one tenth of the assumed **usable** thrust span. Percent thrust and
percent throttle are different quantities.

| Fraction | 0 | 0.1 | 0.2 | 0.3 | 0.4 | 0.5 | 0.6 | 0.7 | 0.8 | 0.9 | 1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| RPM | 19000 | 30600 | 37000 | 41800 | 45600 | 48900 | 51800 | 54400 | 56800 | 59000 | 61500 |

Below idle, `F = 45 (RPM/19000)²` N. From idle upward interpolate the
fraction linearly in RPM and evaluate `F = 45 + 1055 fraction` N.
Above maximum speed continue the last slope up to the numerical speed
bound. Multiply by `clamp(pressure_Pa / 101325, 0.5, 1.2)`.
Sub-idle, overspeed and pressure behavior are assumptions. Windmilling and
unpowered thrust remain crude speed proxies.

## Guard evidence

PathSim 0.24.0 integrates the states with fixed-step RK4. The nominal
plant period is 1 ms. The state bounds are `0 ≤ f ≤ 1`, `0 ≤ n ≤ 1.10`
and `T ≥ −80 °C`. Diagnostics latch the first occurrence of invalid
intermediate stages, outward derivative suppression, equilibrium floors
and post-step corrections until reset. Command saturation, pressure
clamping and thermal capping are recorded separately. A solver exception
stops execution. See [integration](backend_integration.md) and
[verification scope](../verification/model_suitability.md).
