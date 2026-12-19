# Desktop audit · 18 December 2026

The starting point is the local verification branch, including the uncommitted
campaign manager and dashboard. Captures of the default views at 1366 × 768
were local QA outputs. The original captures and supplied dashboard image
are kept outside the checkout with other generated files.

| Surface | Findings | Reuse and migration |
|---|---|---|
| `simulation.examples.live_engine_dashboard` | Matplotlib axes, radio selectors, slider, custom lever and overlaid plant, profile, scenario and timing panels. At laptop size the event line covers status text. Resizing depends on fixed fractions. | Retain `DashboardSimulation`, services, sensor controls, isolated runner and recorder. Put the operator, fault and configuration controls in Qt layouts. |
| `simulation.application.workbench` | Five manually painted pages with clickable rectangles, cycling selectors and manual pagination. Keyboard, copying and sorting are absent. Live simulation uses another window. | Keep `WorkbenchModel`, its cancellation event and campaign worker, backend trace and package inspection. Share one native shell. |
| Offline inspection, comparison and reports | Single run, comparison and event graphs use separate color conventions. GUI signal selection requires repeated clicks. Markdown, CSV and JSON viewers rely on external handlers. | Keep `Recording`, comparison criteria and export functions. Expose linked traces, reports, events and native file dialogs. |
| Open loop, closed loop, EGT and two PathSim plotting examples | Five static Matplotlib figures use default fonts and independent colors. | Share static plot styling. No interactive control surfaces are required for these examples. |
| Interactive terminal, scenario and campaign CLI, run inspector | Text clients work without a display server. | Preserve entry points and avoid Qt imports in their execution paths. |

## Follow-up audit · 19 December 2026

| Operator task | Finding | Change |
|---|---|---|
| Review requirements | The matrix omitted the statement and rationale. | Browse baseline details, criteria, coverage and evidence together. The original engine requirements have a separate reference view. |
| Plan selected tests | Selecting another procedure replaced the previous one. | Stable test IDs survive filtering and sorting. The planner distinguishes requested IDs from additional coverage through shared scenarios. |
| Configure the live engine | Setup and fault controls were hard to find. Paused measurements could conceal a change to the injector. | Direct workspace actions open the existing controls. The worker publishes the configured faults independently of sampled telemetry. |
| Manage local data | Screenshots and repeated campaign packages accumulated inside the checkout. | Default output is under a configurable per-user directory. Dashboard capture is opt-in. Tests use temporary output. |

## Design reference

Reviewed the [Helsing public site](https://helsing.ai/) for its compact groupings,
typographic hierarchy and separation of navigation from content. The design
uses independent Mini-FADEC labels, system typefaces, local icon fonts and an
original graphite and sage palette. No site assets are used.

The migration replaces GUI-specific tests of artist positions and private
Matplotlib widget state with Qt behavioral tests. Keep service, scenario,
model, evidence and deterministic regression tests as independent controls.
