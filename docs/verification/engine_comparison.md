# One controller, two engines

Can the same controller meet the speed requirements when the physical
plant changes? Both JetCat models accept the same commands and return the
same signals in the same units. The software can drive either model.
The speed tests show where the original calibration stops working.

## Run the experiment

From the repository root with the project environment active, run

```bash
python -m simulation.tools.compare_engines
```

The command runs two independent `engine-response` campaigns. It prints
the results and the path to a one-page PDF. The default root is
`~/Mini-FADEC Data`. Use `--output /path/to/data` to choose another.
Each package in `campaigns/` retains its original verdict, recordings,
requirements, source and manifest. The PDF in `comparisons/` reads the
checked packages and plots validated speed relative to each throttle step.
It requires completed tests, identical software, interfaces, timing,
executions and target. A failed requirement remains a valid observation.

### In the workbench

1. In **Test campaigns**, choose **engine-response** and **JetCat P1000-PRO**.
   Keep scenario timing, seed 0 and one repetition. Choose **Run campaign**.
2. In **Requirements**, select **FADEC-SPD-003**. Choose **Investigate**
   to see the check, then **Investigate** again to plot the speed and its
   overshoot limit. Choose **Pin reference** to keep the P1000 trace.
3. Return to **Test campaigns**, change just **Engine profile** to
   **JetCat P550-PRO** and run again. Inspect the same requirement. The
   software ID stays `jetcat-p1000-pro-sil@2.0.0`. In **Signal analysis**,
   change **Simulation time** to **THROTTLE CHANGED**. This aligns both
   curves at the step despite the different startup times. The legend
   names each recorded engine. You can also find both saved campaigns in
   **Overview** by searching for `engine-response`.
4. For manual exploration, use **Live simulation → Restart sim → Engine setup**.
   Select the engine while OFF and press **Start**. After IDLE, set 70%
   throttle. The formal test steps on entry to IDLE. Waiting longer changes
   the initial speed, so use the recorded tests for quantitative comparisons.

The live and campaign selections are independent. Changing a live engine
retains timing, clears commands and faults, and starts paused at zero.
An active recording or engine locks the selector. **Restart sim** saves
the recording and returns to OFF.

## What stays fixed

The P1000-PRO and P550-PRO use the same PathSim equations, solver, actuator
commands, sensors, seed, nominal multirate timing and ISA sea-level ambient
conditions. The speed controller, feedforward, PI gains, startup logic and
protections are identical. The P550-PRO supplies its own [physical
parameters](../configuration/real_engine_profiles.md) and operating envelope.
The [compatibility checks](../configuration/engine_definition_and_fadec_calibration.md)
record the deliberately mismatched pair.

## Results at seed 0

| Draft requirement | P1000-PRO · 1,100 N | P550-PRO · 550 N |
|---|---:|---:|
| FADEC-SPD-001 · Maximum schedule error ≤1 rpm | PASS · 0 rpm | FAIL · 21,500 rpm |
| FADEC-SPD-002 · Within ±2% for 0.5 s by 10 s | PASS · 2.70 s | FAIL · no qualifying dwell |
| FADEC-SPD-003 · Overshoot <3% in 8 s | PASS · 0.68% | FAIL · 14.97% |

**Schedule fit.** The throttle sweep checks the command against the installed
engine's idle and maximum speeds. At full demand the controller requests
61,500 rpm. The P550-PRO model calls for 83,000 rpm, a 21,500 rpm difference.

**Tracking.** Both 70% steps command 19,000 + 0.70 × 42,500 = 48,750 rpm.
The settling and overshoot checks use that same target on both engines.
The P550-PRO peaks at 56,050 rpm and ends the window at 56,010 rpm.
The P1000 feedforward supplies too much fuel for that speed in the smaller
model. Once the error exceeds the controller's ±4,000 rpm integration
band, the integral term stops correcting the offset. The two traces start
at different speeds because each model reaches the IDLE state at its own time.

The experiment demonstrates why an interface test alone cannot establish
closed-loop performance. The dynamics are grey-box assumptions. These
results only characterize the simulated pairings and this software version.

## Wider regression

The full `standard` campaign also exercises protection and fault handling.
For the P550 comparison at seed 0, 19 requirements passed, five failed,
one was incomplete and the ambient objective remained unrun.
`SCN-PROT-001` reached its 36 s timeout. The two speed procedures above
both finished normally. Run the broader comparison with

```bash
python -m simulation.campaigns run standard --profile jetcat-p550-pro
```

The campaign CLI returns exit code 1 for a FAIL verdict. Inspect the
execution column separately to distinguish timeouts from completed tests.
