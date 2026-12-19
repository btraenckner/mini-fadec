# Desktop architecture and verification

## Components and dependencies

The [audit](ui_audit.md) identified two interactive applications with fixed
Matplotlib layouts. A shared Qt Widgets shell now owns navigation, focus,
dialogs, shortcuts, splitters and the event console. PyQtGraph supports
linked numeric views inside the same event loop. Matplotlib continues to
generate reports and example plots. The application uses local files only.

Use the tested Python 3.10 environment. The versions below are pinned in
`requirements-lock.txt`. The Python column describes each distribution's
declared compatibility. The complete project was exercised with CPython
3.10.4 on Intel macOS 13.7.8.

| Distribution | Python | Published license | Purpose |
|---|---|---|---|
| [PySide6-Essentials 6.8.3](https://pypi.org/project/PySide6-Essentials/6.8.3/) and [shiboken6 6.8.3](https://pypi.org/project/shiboken6/6.8.3/) | ≥3.9, <3.14 | LGPL-3.0-only or GPL-2.0-only or GPL-3.0-only | Official Qt bindings, QtCore, QtGui, QtWidgets and QtTest. The add-on modules are unnecessary. |
| [PyQtGraph 0.13.7](https://pypi.org/project/pyqtgraph/0.13.7/) | ≥3.9 | MIT | Interactive NumPy curves, markers, regions and linked axes |
| [QtAwesome 1.4.0](https://pypi.org/project/QtAwesome/1.4.0/) and [QtPy 2.4.3](https://pypi.org/project/QtPy/2.4.3/) | ≥3.7 | MIT | Local icon fonts and binding adapter |
| [pytest-qt 4.5.0](https://pypi.org/project/pytest-qt/4.5.0/) | ≥3.9 | MIT | Native input, event-loop and shutdown tests |

The `mdi6` icons use the [Material Design Icons font](https://github.com/Templarian/MaterialDesign-Webfont/blob/master/LICENSE)
under Apache-2.0. Preserve applicable font and binary notices if packaging
the program. These dependency licenses are separate from the project's
own license decision. The [public visual reference](https://helsing.ai/)
informed the restrained hierarchy. No website assets or web fonts ship
with Mini-FADEC.

```bash
python3.10 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt -c requirements-lock.txt
python -m pip check
python -m simulation.application.workbench
```

Use a virtual environment with one Qt binding. The wheels bring the Qt
runtime. The Linux CI action installs EGL, OpenGL, xkbcommon, Fontconfig
and DejaVu fonts, then starts a Qt application with the offscreen platform
before running tests. A graphical session and the host platform's display libraries
are needed for desktop use. For an offline install, first stage the
matching wheels on a connected machine using the same Python, operating
system and CPU. Then transfer the wheel directory.

```bash
python -m pip download --only-binary=:all: -r requirements-dev.txt -c requirements-lock.txt -d wheels
python -m pip install --no-index --find-links wheels -r requirements-dev.txt -c requirements-lock.txt
```

## Design system

- `simulation/ui/design.py` defines the immutable theme, status names,
  icon identifiers, line roles and static figure styling. It imports no
  Qt modules. Background, surfaces, focus, selection, text contrast and
  chart colors come from this module. The default palette uses graphite,
  warm text and sage. A future palette can be selected here at startup.
- `theme.py` maps the tokens into a Qt palette, Fusion widget style and a
  single style sheet. It resolves installed sans and fixed-width families
  with Qt system fallbacks. Spacing starts at 4 logical pixels. Standard
  controls use a 32-pixel target and tables use 34-pixel rows. Qt handles
  device scaling. Labels and icons accompany verdict colors.
- `widgets.py` assembles native layouts and controls. `Rows` projects
  backend fields into a `QAbstractTableModel`. Test checkboxes store stable
  catalogue IDs independently of read-only evidence. A sort/filter proxy
  maps selections to original records. Display precision is separate
  from copied values. Selected row details, tooltips, scrollbars and
  splitters keep long identifiers accessible.
- `charts.py` owns PyQtGraph axes, legends, inspection cursors, event
  markers and window regions. Measurements, truth, validated values,
  commands, targets, thresholds and comparisons use separate styles.
  Static exports use the same tokens, with space reserved for legends.
  The plotting code keeps native timestamps and gaps. Evaluation windows
  and supported limits use the existing `Recording` and comparison helpers.

## Ownership and timing

`simulation.application.workbench` opens the shared `QMainWindow`.
`simulation.examples.live_engine_dashboard` opens the same shell on its
live page. `shell.py` coordinates nine real workspaces. `review.py`,
`planning.py`, `analysis.py` and `live.py` contain the domain views. No
widget participates in a scheduler release or decides a verdict.

- The live `QThread` owns `DashboardSimulation` after construction. A
  command queue serializes operator input. The worker passes monotonic
  elapsed time to the existing fixed-step adapter and publishes a detached
  display frame through a lock. A Qt timer takes the latest frame. Dropped
  display frames do not drop scheduled recordings. Pacing retains the
  existing catch-up cap. Inspect the timing tab for logical task releases.
- `WorkbenchModel` validates a plan and submits `run_campaign` to its
  single-worker executor. A queue delivers progress to the main thread.
  The worker inspects the package before the model accepts the result.
  Active live command ownership and campaign execution are mutually
  exclusive in the shell.
- A separate serialized worker opens packages, reads CSV samples and
  renders detached Matplotlib export figures. Widget updates run on the
  main thread. The desktop displays a review warning for incomplete data
  while leaving the source result and requirement records intact.
- Closing requests cooperative cancellation and live worker interruption.
  The Qt event loop stays available until pending file operations, the
  campaign and recorder finalization finish. The shell saves splitter
  state in `QSettings` under `Mini-FADEC/Workbench`. Forced process
  termination cannot provide these guarantees.

## Reproduce the checks

```bash
QT_QPA_PLATFORM=offscreen MPLBACKEND=Agg python -m pytest -q \
  tests/ui tests/unit/test_live_dashboard.py tests/unit/test_workbench.py
data="${MINI_FADEC_DATA_DIR:-$HOME/Mini-FADEC Data}"
QT_QPA_PLATFORM=offscreen MPLBACKEND=Agg python -m pytest -q --junitxml="$data/reports/tests.xml"
ruff check .
```

For the screenshot exercise, use complete packages from both model runs.
The nonlinear assessment may return a nonzero status because of engineering
failures. Inspect each package before selecting it. Run the following in
the project root with the virtual environment active.

```bash
data="${MINI_FADEC_DATA_DIR:-$HOME/Mini-FADEC Data}"
nonlinear=$(ls -dt "$data"/campaigns/*_system-pathsim_* | head -n 1)
reference=$(ls -dt "$data"/campaigns/*_standard_* | head -n 1)
QT_QPA_PLATFORM=offscreen PYTHONPATH=. python tests/ui/capture.py "$nonlinear" --compare "$reference"
```

The capture script uses temporary settings, starts the reference simulation,
commands throttle after idle, pauses it and visits every page. It follows
`FADEC-SPD-003` into its recorded overshoot trace, opens the live tabs and
optionally compares the other plant. Full windows are written under
`$data/ui/after/{1366x768,1920x1080}/`. The script replaces those
captures unless given a different `--output` directory. These are local QA
outputs and stay out of version control. The pytest session uses a temporary
data directory for implicit output and removes it when the session ends.

## Verification scope and limitations

During migration the Qt offscreen platform rendered both requested window
sizes. Review exposed a collapsed filter, status text outside the window,
wide legends, a hidden selected check and cramped chart axes when opening
the console. The shared controls, layout and plot sizing were adjusted.
The laptop view moves secondary catalogue fields into the procedure
inspector. Opening the console may make the live charts scroll vertically.

The smoke repeat and seed-zero nonlinear throttle-step reruns matched the
archived evaluator results and all 15 snapshot, event and telemetry CSVs
byte for byte. The original widget-specific tests were ported to Qt. The
backend regression suites remain independent of those desktop checks.

Offscreen windows exercise actual Qt widgets and rendering. They leave
physical monitor transitions, screen readers, native file pickers and
external document handlers for desktop verification. The interactive
comparison supports one pinned reference and one current run. Use the
[CLI](../verification/workbench.md#inspect-from-the-command-line) for
additional recordings, multiple signal panels or a numbered event.
Large recording arrays and full campaign summaries are held in memory.
Only the dark palette is implemented.
