# Engineering workbench and signal analysis

## Launch

Use the [tested environment](../../README.md#get-started) and run one of these
commands in a terminal at the repository root. Qt uses the local desktop.
No browser, server, cloud account or network is needed for operation.

```bash
source .venv/bin/activate
python -m simulation.application.workbench
python -m simulation.application.workbench --campaign smoke
python -m simulation.examples.live_engine_dashboard
```

The first command after activation opens **Overview** with a smoke plan.
`--campaign` accepts [built-in names and JSON plans](campaigns.md) and opens
**Test campaigns**. The live example starts in **Live simulation** with
the simulation clock advancing and the engine OFF. Closing that launcher
saves its final window under `<root>/live/` with a unique filename.

## Try a verification run

1. Choose **Test campaigns**. Select **smoke**, the reference profile,
   `first_order`, scenario timing, seed `0` and one repetition. The plan
   lists hot-start cutoff and hung-start timeout. For a repeatability check,
   change repetitions to two. Press Enter to validate edited seed lists.
2. Select **Run campaign**. Check progress and the execution column. Browse
   another workspace while it runs. The live controls stay locked until
   the campaign finishes. **Cancel** asks for confirmation, stops the
   runner cooperatively and leaves a package with partial evidence.
3. Choose **View results**. A normal reference smoke run passes both
   procedures. The rest of the baseline remains unrun. **Evidence** shows
   run verdicts separately from execution state. Select a check to see
   its measured value, limits, margin and diagnostic. Use **Report**,
   **Matrix**, **Manifest** or **Run report** to open local files with
   their system handlers.
4. **Overview** shows baseline counts and a searchable package history.
   Select a row and choose **Open selected**. **Open package** accepts a
   directory containing `checksums.json`. Verification runs in the
   background before installing the result. A failed inspection leaves the
   previous package selected and reports the error in **Console**.

For the latest smoke package under the default root, use

```bash
package=$(ls -dt artifacts/campaigns/*_smoke_* | head -n 1)
python -m simulation.application.workbench --open "$package"
```

**Model and config** shows recorded plant parameters, software, definitions
and revisions for a loaded package. With no package loaded it describes
the current plan. The **Test campaigns** editor always describes the next
execution. Opening a package preserves that plan. Changing a plan clears
the displayed evidence without changing stored files. The active root
controls where the desktop writes campaigns, including plans loaded with
**Load JSON**. Set it in **Settings** or pass `--root`. A command-line
`--campaign` uses the campaign output unless `--root` is supplied.

## Follow a failure

1. In **Test cases**, search for `TC-SPD-002`, read its procedure and
   select **Plan selected test**. Choose `pathsim_greybox_v1`, the reference
   profile, scenario timing and seed `0`. Run it or open a saved
   `system-pathsim` package.
2. In **Traceability**, find `FADEC-SPD-003`. **View test** returns to the
   linked procedure. **Investigate** selects the recorded execution and
   evaluator in **Evidence**. The seed-zero nonlinear run in the
   [integrated assessment](integrated_findings.md) shows roughly 7.029%
   overshoot against 3%. The negative margin belongs to that configuration.
3. Choose **Investigate** again. **Signal analysis** selects the validated
   speed, highlights the evaluation window, and shows the overshoot limit
   and recorded violation. Switch to **Recorded events** and double-click
   an event to zoom around its timestamp. Double-click a check to focus its
   corresponding signal when available.
4. Choose **Pin reference** and open the same scenario in a `standard`
   package. The pinned run stays R1 and the new recording becomes R2.
   Review the **Configuration** tab before comparing. Select a shared
   event for time alignment. The displayed time origin moves to the
   first occurrence in each recording. **Unpin reference** ends comparison.
5. Scroll to zoom, drag to pan, hover for the nearest recorded values
   and timestamps, and click a legend symbol to toggle a line.
   **Reset view** restores autoscaling. **Export PNG** writes a new static
   plot of the selected signal, available checks and event lanes under
   `<root>/plots/`. It includes the full recording, independently of zoom.
   The console gives the path.

![Recorded overshoot in the nonlinear and reference runs](images/recorded-comparison.png)

**Load recording** accepts a single run directory with metadata and CSV
files, including manual recordings. It reads the files directly. Use
**Open package** for package integrity checks. A manual recording without
an evaluation is **NOT RUN**. Incomplete files and sample-count warnings
are displayed alongside the data. A recorded pass with a detected data
gap is shown as **INCOMPLETE** for review. Stored verdicts are unchanged.

## Exercise live controls

- The main launcher opens a paused operator session. With the engine OFF
  and recording stopped, choose **Setup** in manual mode to select a
  profile, plant and scheduler. Changes create a fresh runtime. This
  session is independent of the next campaign and its evidence.
- Enter a run name and select **Record**, then **Start**. After **IDLE**,
  try 70% throttle. **Pause** freezes advancement and **Resume** continues.
  Engine state and simulation clock are separate. Check the monitor for
  simulated truth, measured and validated values, sensor periods, target
  speed, requested and applied fuel, and protection signals. A dash means
  unavailable. **Export** saves the visible live charts through a file
  dialog.
- In **Faults**, choose EGT and **Dropout**, then **Inject / replace**.
  Observe health, validated signal and cutoff events while time advances.
  **Clear channel** starts validator recovery. Clearing a simulated fault
  does not reset a latched engine fault. **Reset** follows the existing
  reset interlocks. **Shutdown** requests normal shutdown.
- **Timing** lists task counters and release ticks. **Details** exposes
  snapshot values, held flags, limiter reasons, numerical guards and
  available PathSim diagnostics. Use **Console** for recent events and
  errors. **Stop rec** finalizes the manual files under `artifacts/runs/`
  by default. **Inspect** sends the recording to signal analysis.
- Select **Scenario runner**, choose a procedure and click **Run scenario**.
  The procedure owns commands and recording. **Cancel** keeps partial
  evidence. Return to **Manual control** after completion. Pause manual
  advancement and end recording before starting a campaign. Close the
  window normally to let the worker finish writing its files.

## Navigation and preferences

Use Command on macOS and Ctrl on Linux or Windows. Number keys follow
the sidebar order. Use Tab to move focus and Enter to activate a table row.

| Shortcut | Action |
|---|---|
| Ctrl+1 through Ctrl+9 | Switch workspaces |
| Ctrl+O | Open a campaign package |
| Ctrl+F | Focus a visible table search |
| Ctrl+J | Toggle the event console |
| Ctrl+C | Copy the current cell at full precision |

Click headings to sort, drag dividers to resize and right-click a cell to
copy a value or a complete tab-separated row. Hover for unabridged fields.
**Settings** saves the display refresh, live plot duration, evidence root
and optional splitter sizes locally. The refresh interval only affects
presentation. See [desktop architecture and QA](../architecture/desktop.md)
for dependency details and automated test commands.

## Inspect from the command line

The existing single-run tools take a run directory containing `metadata.json`.
After executing `standard` and `system-pathsim`, select the throttle-step
procedure from each report. In the built-in plans with one seed and one
repetition, this is `run-0002`. Check the scenario ID when using other plans.

```bash
standard=$(ls -dt artifacts/campaigns/*_standard_* | head -n 1)
nonlinear=$(ls -dt artifacts/campaigns/*_system-pathsim_* | head -n 1)
a=$(echo "$standard"/runs/run-0002/*)
b=$(echo "$nonlinear"/runs/run-0002/*)
python -m simulation.tools.inspect_run "$b"
python -m simulation.tools.plot_run "$a" "$b" --list --events
python -m simulation.tools.plot_run "$a" "$b" \
  --signals validated_rotor_speed_rpm rotor_acceleration_rpm_per_s \
  --align-event THROTTLE_CHANGED --output comparison.png
python -m simulation.tools.plot_run "$b" --signals validated_rotor_speed_rpm \
  --requirement REQ-TRANSIENT-OVERSHOOT --output overshoot.png
```

Use `MPLBACKEND=Agg` for headless export. Supply more run directories before
the options for additional traces. The extended plotting path creates a new
file and rejects an existing output name. A single directory without analysis
options retains the original seven-panel telemetry plot.

### How to read the comparison

- `--list` prints available numeric fields, units, sample source, verdicts,
  recorded evaluator definitions, windows and configuration differences.
  `--events` adds the event log. Compare backend, calibration, seed and timing
  before attributing a difference to the control software.
- Default time is simulation time. `--align-event` shifts each recording to
  the first occurrence of that event. Quote `'THROTTLE_CHANGED#2'` to request
  the second. Check older schema 1.0 operator events against recorded action
  times because they used the last held sample timestamp. Schema 1.1 uses
  current scheduler time. An absent occurrence is an error. Repeated `--event` options
  choose event types. Non-informational events remain visible.
- Trace colors and dash patterns distinguish model truth, raw sensors,
  validated signals, commands and comparisons. Red dashed lines show supported
  numeric thresholds or settling bands. Shading uses saved evaluation times
  or an executed reference action and the criterion duration. Red markers
  identify a recorded violation or evaluation time when available. Use
  `requirements.json` for a check without a numeric plot representation.
- Scenario analysis prefers `snapshots.csv`. Older and interactive runs can
  use `telemetry.csv`. Native sampling is preserved without smoothing or
  time-grid conversion. A coarser recording cannot establish a shorter
  transient deadline. The tool warns about sample counts, gaps, unavailable
  reports and incomplete recordings where detectable. Empty cells and large
  sampling gaps break lines. Non-increasing timestamps, absent requested
  signals or incompatible declared units reject the comparison.
- A plot explains the stored verdict. It cannot certify missing samples or
  change an evaluation. Verify the parent package with `inspect` before
  relying on individual run files copied elsewhere.
