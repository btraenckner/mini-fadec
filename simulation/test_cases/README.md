# Mini-FADEC test scripts

Each [catalogue entry](../../docs/verification/test_case_catalog.md) has a
Python file named after its ID. For example, `TC-SPD-002` is
[tc_spd_002.py](tc_spd_002.py). Open the file in your editor, or select the
test in the workbench and choose **View script → Copy path**.

## Try a throttle change

1. From the repository root with your virtual environment active, run
   `python simulation/test_cases/tc_spd_002.py`. Keep the output path.
2. In [tc_spd_002.py](tc_spd_002.py), find `large_throttle_step_scenario()`.
   Change the first argument of `set_throttle` from `0.7` to `0.6`. Keep
   `name="large_throttle_step"` so the acceleration, overshoot and settling
   checks still find the step.
3. Save and run the same command again. Each invocation writes a new evidence
   package. Use **Open package** to review each run, or find
   `REQ-TRANSIENT-OVERSHOOT` in each `summary.json`. With the P1000-PRO
   calibration, `expected_value` changes from 48,750 to 44,500 rpm.
   The overshoot limit stays at 3%.
4. Restore the original demand for the baseline run. Restart any open
   workbench to load saved changes before running a campaign.

Run a single file from your IDE or use the campaign options in a terminal.
For example, these commands select a different plant or repeat a sensor test.

```bash
python -m simulation.test_cases.tc_spd_002 --profile jetcat-p550-pro
python simulation/test_cases/tc_sens_002.py --repeat 2
python simulation/test_cases/tc_spd_002.py --help
```

Default output goes to `~/Mini-FADEC Data/campaigns/`. Use `--output` to
choose another root. The [campaign exit codes](../../docs/verification/campaigns.md)
apply to scripts too. A failing check returns 1 and incomplete coverage returns
3. The environmental case still requires additional evidence for a full pass.

## Read the commands

The following short example shows the action sequence for a new manoeuvre.
The existing files also specify named steps, checks and end conditions.

```python
from simulation.test_cases.commands import start_recording

run = start_recording("throttle_example")
run.at(0.10).start_engine()
run.when_state("IDLE", by_s=12.0).set_throttle(0.7)
run.after(5.0, by_s=18.0).set_throttle(0.0)
run.after(3.0, by_s=22.0).shutdown()
```

The [commands](commands.py) build a procedure in simulation time. The runner
then starts the recording before the first action and finalizes it when the
run ends. A script returns `run.finish(...)` with its scenario ID, maximum
duration, expected end state and executable requirements.

| Expression | Meaning |
|---|---|
| `run.at(0.10)` | Issue the command at 0.10 s from the start of the simulation. |
| `run.when_state("IDLE", by_s=12.0)` | Act when the engine reaches IDLE, with an absolute deadline of 12 s. |
| `run.after(5.0, by_s=18.0)` | Wait five simulated seconds after the preceding command succeeds. The deadline is still measured from simulation start. |
| `run.after(1.0, since="step", by_s=18.0)` | Measure the delay from an earlier command named `step`. |
| `set_throttle(0.7)` | Request 70% normalized throttle. The controller schedules the speed target. |
| `inject_sensor_fault(channel, fault)`, `clear_sensor_fault(channel)` | Change a simulated sensor. See the [fault matrix](tc_sens_004.py) for fault types and durations. |
| `request_fault()`, `reset_fadec()` | Exercise the [fault reset interlock](tc_ops_003.py). |
| `mark("settling complete")` | Put a timestamped marker in the recording. |

Use unique `name=` values for steps referenced by checks. Unnamed repeated
commands are numbered automatically. When adding a step, check whether a
subsequent `after(...)` should still follow the earlier command by name.

## Find the right file to edit

The speed, acceleration and fuel checks can use the same recorded manoeuvre.
Selecting several of them in one campaign runs each required scenario once
per seed and repetition. Each case file is runnable on its own.

| What you want to change | Where to edit |
|---|---|
| Start, run, return to idle and shut down | [TC-OPS-001](tc_ops_001.py) defines the sequence. [TC-OPS-002](tc_ops_002.py) checks shutdown time. |
| Throttle step and tracking limits | [TC-SPD-002](tc_spd_002.py) defines the step, overshoot and settling checks. [TC-ACC-001](tc_acc_001.py) checks acceleration and [TC-ACT-001](tc_act_001.py) checks fuel bounds. |
| RPM or EGT dropout | [TC-SENS-002](tc_sens_002.py) and [TC-SENS-003](tc_sens_003.py) define the stimuli. [dropout.py](dropout.py) shares the response checks. |
| Timing and environment | [TC-SCH-001](tc_sch_001.py) and [TC-ENV-001](tc_env_001.py) apply timing or ambient conditions to existing procedures. |

Files that reuse manoeuvres list their sources under `Shared commands`.
Changing a shared command affects every case that uses it. The
[formal catalogue](../verification/test_cases.py) controls the requirement
links and procedure descriptions. If you permanently change a procedure,
review its catalogue entry and linked criteria as well.

The workbench preview shows the local scripts loaded at startup.
For a past run, look in that package's `source.zip` and the executed
`scenario.json` under `runs/`. Saved packages retain their original results.
