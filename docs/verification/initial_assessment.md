# Verification platform starting point

Reviewed clean main at `5435da87209c4ca30c136447cc60ada8f3822094` on
2026-12-17 with Python 3.10.4, PathSim 0.24.0 and Matplotlib Agg.

| Original check | Observation |
|---|---|
| `python -m pytest -q` | 501 passed in 296.74 s |
| `ruff check .` | Clean |
| `python -m simulation.scenarios.cli run-all` | 18 completed, all PASS |
| `run SCN-PLANT-PS-001` | 4 checks passed |
| `run SCN-SCHED-006` | Experimental slow-sensor case failed REQ-RPM-FUEL-CUTOFF, 20 ms observed against 10 ms |

A separate negative probe replaced the smoke checks with one critical numeric
maximum referencing an absent action. It returned COMPLETED and PASS with its
only check NOT_EVALUATED. No mandatory regression exposed this defect.

The shared service, scheduler, recorder, scenario definitions, baseline,
catalogue, reports and dashboard provide reusable boundaries. Review found
unreported state guards, initial measurements copied from truth, a schedule
oracle inferred from observed endpoints, configured order substituted for
actual execution, and structural trace links without achieved coverage.

## Implementation plan

1. Preserve both backends and controller boundaries. Instrument model limits,
   verify against analytical cases and scope the model capabilities.
2. Enforce evidence and applicability rules, audit actual releases and derive
   achieved trace from the controlled links.
3. Validate versioned campaign selections and reuse isolated runner instances.
   Package configuration, actual results, gaps and evidence for replay.
4. Extend recorded signal analysis and the Matplotlib application. Test
   headless operation, pin dependencies, add CI and document reproduction.
