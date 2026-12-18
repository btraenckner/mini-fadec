# Desktop audit · 18 December 2026

The starting point is the local verification branch, including the uncommitted
campaign manager and dashboard. Captures of the default views at 1366 × 768
are under `artifacts/ui/before/`. The supplied dashboard result in `results/`
is independent user output.

| Surface | Findings | Reuse and migration |
|---|---|---|
| `simulation.examples.live_engine_dashboard` | Matplotlib axes, radio selectors, slider, custom lever and overlaid plant, profile, scenario and timing panels. At laptop size the event line covers status text. Resizing depends on fixed fractions. | Retain `DashboardSimulation`, services, sensor controls, isolated runner and recorder. Put the operator, fault and configuration controls in Qt layouts. |
| `simulation.application.workbench` | Five manually painted pages with clickable rectangles, cycling selectors and manual pagination. Keyboard, copying and sorting are absent. Live simulation uses another window. | Keep `WorkbenchModel`, its cancellation event and campaign worker, backend trace and package inspection. Share one native shell. |
| Offline inspection, comparison and reports | Single run, comparison and event graphs use separate color conventions. GUI signal selection requires repeated clicks. Markdown, CSV and JSON viewers rely on external handlers. | Keep `Recording`, comparison criteria and export functions. Expose linked traces, reports, events and native file dialogs. |
| Open loop, closed loop, EGT and two PathSim plotting examples | Five static Matplotlib figures use default fonts and independent colors. | Share static plot styling. No interactive control surfaces are required for these examples. |
| Interactive terminal, scenario and campaign CLI, run inspector | Text clients work without a display server. | Preserve entry points and avoid Qt imports in their execution paths. |

Reviewed the [Helsing public site](https://helsing.ai/) for its compact groupings,
typographic hierarchy and separation of navigation from content. The design
uses independent Mini-FADEC labels, system typefaces, local icon fonts and an
original graphite and sage palette. No site assets are used.

The migration replaces GUI-specific tests of artist positions and private
Matplotlib widget state with Qt behavioral tests. Keep service, scenario,
model, evidence and deterministic regression tests as independent controls.
