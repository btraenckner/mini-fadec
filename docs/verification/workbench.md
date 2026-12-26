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
the simulation clock advancing and the engine OFF. Use **Export** to save
a plot. Closing the dashboard no longer takes an automatic screenshot.

## Local data

The default base is `~/Mini-FADEC Data`. Set `MINI_FADEC_DATA_DIR` before
launch to choose another location. Campaigns use the `campaigns` subdirectory.
Individual scenarios and manual recordings use `runs`. Existing packages can
be opened from any directory. Move a whole package together to preserve the
relative file paths and checksums. **Settings → Evidence root** and `--root`
override the campaign location. The live recorder follows the base directory independently.

## Analyse a requirement

1. Open **Requirements**. **Control software** lists all 26 baseline entries,
   including those outside the current plan. Search by ID, statement, rationale,
   acceptance criterion, linked test or evaluator. Combine search with the
   verdict filter. Select a row to read the details pane and scroll for the
   complete coverage, evidence gap, applicability and source.
2. With a package open, the inspector reads its own `baseline.json`. The lower
   table shows scenario and evaluator links. Scroll across for limits, margin,
   seed and timing. **View test** opens the procedure. **Investigate** follows
   an available recording into **Evidence**.
3. Choose **Engine model · historical** for the six original EMR statements.
   These have no verification verdict. The JetCat speed range supersedes
   `EMR-001` and the start and shutdown sequence supersedes `EMR-006`. Switch back to **Control software** to
   resume evidence review.

## Build a custom campaign

1. In **Test cases**, check `TC-START-001`, then search for and check
   `TC-START-002`. Checks persist across filters and take precedence over
   highlighted rows. **Check visible** adds the filtered list. **Clear selection**
   clears the set. With no checks, use a single row, Shift or Ctrl/Cmd selection.
2. Optionally enter a unique campaign ID such as `start-checks`. Use letters,
   digits, underscores or hyphens, beginning with a letter or digit. Choose
   **Plan 2 tests**. Review the selected IDs and execution table. Shared
   scenarios run once per seed and repetition. Other tests may also be
   covered when all their scenarios are present.
3. Check the JetCat profile and PathSim plant, then set timing, seeds
   and repetitions in **Test campaigns**. Use **Save JSON** to reuse a validated selection later with
   **Load JSON**. The file dialogs default to `plans` under the local data
   directory. The saved plan leaves the output path to the receiving workbench. **Run campaign** starts the selected procedures. For the two
   startup tests, expect two executions at seed 0 with one repetition.

## Try a verification run

1. Choose **Test campaigns**. Select **smoke** with **JetCat P1000-PRO**,
   scenario timing, seed `0` and one repetition. The plan
   lists hot-start cutoff and hung-start timeout. For a repeatability check,
   change repetitions to two. Press Enter to validate edited seed lists.
2. Select **Run campaign**. Check progress and the execution column. Browse
   another workspace while it runs. The live controls stay locked until
   the campaign finishes. **Cancel** asks for confirmation, stops the
   runner cooperatively and leaves a package with partial evidence.
3. Choose **View results**. A normal JetCat smoke run passes both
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
data="${MINI_FADEC_DATA_DIR:-$HOME/Mini-FADEC Data}"
package=$(ls -dt "$data"/campaigns/*_smoke_* | head -n 1)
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

## Investigate a transient

Select **Test cases → TC-SPD-002 → View script** to read the Python procedure.
The file selector also lists the scripts for shared checks and commands.
**Copy path** copies the selected file's absolute path for your editor.
The preview shows local code loaded at startup, even when reviewing a saved
campaign. For the scripts used by that campaign, see its `source.zip`.
After editing a [test script](../../simulation/test_cases/README.md), restart
the application or run the file directly from the terminal.

1. In **Test cases**, search for `TC-SPD-002`, read its procedure and
   select **Plan selected test**. Use scenario timing and seed `0`. Run
   the selection or open a saved `standard` package.
2. In **Requirements**, find `FADEC-SPD-003`. **View test** returns to the
   linked procedure. **Investigate** selects the recorded execution and
   evaluator in **Evidence**. The [integrated assessment](integrated_findings.md)
   measured 0.677% overshoot against 3%. To reproduce the comparison below,
   open an older JetCat package first and investigate the same requirement.
   The original JetCat run measured 18.667%.
3. Choose **Investigate** again. **Signal analysis** selects the validated
   speed, highlights the evaluation window, and shows the overshoot limit
   and any recorded violation. Switch to **Recorded events** and double-click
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

![JetCat overshoot before and after the Phase 2 changes](images/recorded-comparison.png)

**Load recording** accepts a single run directory with metadata and CSV
files, including manual recordings. It reads the files directly. Use
**Open package** for package integrity checks. A manual recording without
an evaluation is **NOT RUN**. Incomplete files and sample-count warnings
are displayed alongside the data. A recorded pass with a detected data
gap is shown as **INCOMPLETE** for review. Stored verdicts are unchanged.

## Exercise live controls

- The main launcher opens a paused operator session. With the engine OFF
  and recording stopped, choose **Engine setup** in manual mode to inspect the
  two JetCat profiles and change timing. Choose **Engine profile** to swap
  the engine. This creates a fresh paused run with the same P1000-PRO FADEC.
  The P550-PRO is a deliberate mismatch for simulation. The live session
  is independent of the next campaign. Follow the [engine comparison](engine_comparison.md)
  to repeat the same tests on both plants.
- Enter a run name and select **Record**, then **Start**. After **IDLE**,
  try 70% throttle. **Pause** freezes advancement and **Resume** continues.
  Engine state and simulation clock are separate. Check the monitor for
  simulated truth, measured and validated values, sensor periods, target
  speed, requested and applied fuel, and protection signals. A dash means
  unavailable. **Fit plots** restores the chart scale. **Export** saves
  the visible live charts through a file dialog. In narrow windows these
  two buttons show icons, and **Engine setup** and **Sensor faults** are
  shortened to **Setup** and **Faults**.
- In **Sensor faults**, select rotor speed or EGT. Choose **Bias**, **Stuck**,
  **Dropout**, **Forced value**, **Noise** or **Drift**. Set a value if needed
  and click **Inject / replace**. Each channel holds one fault. While paused,
  the panel shows the configured fault immediately. **Step** advances one
  simulation step. **Resume** continues normal sampling. Watch sensor health
  and the measured and validated traces.
- **Clear channel** and **Clear both** start sensor recovery. **Simulate fuel
  loss** is a separate actuator fault with its own **Restore fuel delivery**
  control. **Fault** requests an engine fault. Clearing an injection leaves
  latched engine faults in place. **Reset FADEC** follows the existing reset
  interlocks. **Shutdown** requests normal shutdown.
- During manual recording, enter an event description and choose **Add marker**
  to record the current simulation time in the event stream.
- **Timing** lists task counters and release ticks. **Details** exposes
  snapshot values, held flags, limiter reasons, numerical guards and
  available PathSim diagnostics. Use **Console** for recent events and
  errors. **Stop rec** finalizes the manual files under `~/Mini-FADEC Data/runs/`
  by default. **Inspect** sends the recording to signal analysis.
- Select **Scenario runner**, choose a procedure and click **Run scenario**.
  The procedure owns commands and recording. **Cancel** keeps partial
  evidence. Return to **Manual control** after completion. Pause manual
  advancement and end recording before starting a campaign. Close the
  window normally to let the worker finish writing its files.

## Restart the live simulation

Choose **Restart sim** beside **Pause/Resume** and confirm. You can do
this while the engine is running, paused or in **FAULT**. The workbench
returns to **Manual control**, paused at 0 s with the engine **OFF**.
It rebuilds the plant, sensors, FADEC and scheduler, clears the live plots,
commands and injected faults, and sets throttle to zero. The engine
configuration and timing preset stay the same. Press **Start** to run again.

- During manual recording, restart stops and saves the recording first.
- During a running or paused live scenario, restart cancels the scenario
  and saves its partial results. A finished scenario keeps its original result.
- After a plant **ERROR**, **Resume** is disabled. **Restart sim** works
  immediately. A recording interrupted by the error stays marked incomplete.

Use **Inspect** to open the saved run. Choosing **No** in the confirmation
dialog leaves the current session running or paused as before.

To clear an engine **FAULT** within the same run, clear its cause, wait
for the rotor to stop and choose **Reset FADEC**. The clock and plots continue.
Both sensors must show **VALID**. In the 1 ms single-rate preset, simulated
EGT noise can repeatedly trigger the rate check and keep the channel
**SUSPECT** even after the engine stops.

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
To compare two noise seeds, execute `standard` twice as shown below. In each
single-seed run the throttle step is `run-0002`. Seed 1 alone produces
sensitivity data with incomplete coverage because the reference seed is absent.

```bash
data="${MINI_FADEC_DATA_DIR:-$HOME/Mini-FADEC Data}"
python -m simulation.campaigns run standard --seed 0 --output "$data/seed0"
python -m simulation.campaigns run standard --seed 1 --output "$data/seed1"
standard=$(ls -dt "$data"/seed0/*_standard_* | head -n 1)
comparison=$(ls -dt "$data"/seed1/*_standard_* | head -n 1)
a=$(echo "$standard"/runs/run-0002/*)
b=$(echo "$comparison"/runs/run-0002/*)
mkdir -p "$data/plots"
python -m simulation.tools.inspect_run "$b"
python -m simulation.tools.plot_run "$a" "$b" --list --events
python -m simulation.tools.plot_run "$a" "$b" \
  --signals validated_rotor_speed_rpm rotor_acceleration_rpm_per_s \
  --align-event THROTTLE_CHANGED --output "$data/plots/comparison.png"
python -m simulation.tools.plot_run "$b" --signals validated_rotor_speed_rpm \
  --requirement REQ-TRANSIENT-OVERSHOOT --output "$data/plots/overshoot.png"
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
