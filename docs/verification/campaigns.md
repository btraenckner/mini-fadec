# Verification campaigns and recorded evidence

A campaign is one controlled configuration and a finite set of procedures.
The default plant is the JetCat P1000-PRO. The manager validates
the whole plan before running a scenario. Each scenario, seed and repetition
gets a fresh runner, application, plant, scheduler, recorder and output path.

## Select and execute

From the repository root with the [development environment](../../README.md)
active, try these commands.

```bash
python -m simulation.campaigns list
python -m simulation.campaigns tests
python -m simulation.campaigns show standard
python -m simulation.campaigns validate standard
python -m simulation.campaigns run standard
python -m simulation.campaigns test TC-START-001 --plant pathsim_greybox_v1 --repeat 2
python -m simulation.campaigns run smoke --seed 0 --seed 5
```

| Built-in selection | Intended question |
|---|---|
| `standard` | Do the 23 fully executable formal tests pass on JetCat PathSim? Shared procedures yield 18 scenario executions per seed and repetition. |
| `engine-response` | How does the selected engine respond to the fixed P1000-PRO controller? Run the throttle sweep and 70% step. [Compare both engines](engine_comparison.md). |
| `smoke` | Do the hot-start and hung-start procedures complete with sufficient evidence? |
| `ambient` | Can three synthetic environmental challenges run? The formal environmental objective remains incomplete. |
| `pathsim` | Do the three standalone development procedures run on their designated plant? |
| `latency` | Does the slow-sensor experiment meet the cutoff deadline? |

The legacy CLI name `system-pathsim` resolves to `standard` and writes a
`standard` package. The last two groups in the table can yield a scenario verdict without executing a formal
baseline requirement. Neither credits a regression procedure by similarity.

The CLI reports progress on standard error and prints the final package path
on standard output. Ctrl+C requests cooperative cancellation between steps.
Started work retains available evidence. Later procedures remain `NOT_RUN`.
An interrupted file write may leave an unfinished directory. Preserve it for
diagnosis and rerun into a new package.

## Campaign definition 1.0

`show` prints the complete JSON definition, including defaults. This minimal
selection uses the current baseline and test catalogue.

```json
{
  "schema_version": "1.0",
  "campaign_id": "start-repeat",
  "description": "Check JetCat hot-start repeatability",
  "baseline_version": "0.1.0",
  "catalog_version": "0.3.0",
  "test_cases": ["TC-START-001"],
  "seeds": [0],
  "repetitions": 2
}
```

Save the object as `start-repeat.json` and use the same path for `validate`
and `run`. Unknown keys, duplicate JSON fields and incompatible selections
are rejected. Review the resolved plan and manifest before using the results.

| Selection | Rules |
|---|---|
| `test_cases`, `scenario_groups` | Select at least one test or group. Groups are `regression`, `environment`, `pathsim`, `slow-controller` and `slow-sensors`. Procedures are deduplicated in library order. Every check in a selected scenario runs. All tests whose full set of scenarios is included enter scope. |
| `engine_profile`, `plant` | Choose `jetcat-p1000-pro` (default) or `jetcat-p550-pro` (comparison only). Both use `pathsim_greybox_v1`. |
| `software_configuration` | Both profiles resolve to `jetcat-p1000-pro-sil@2.0.0`. The source archive identifies the software implementation. |
| `scheduler_preset` | `scenario` uses the required preset or `nominal-multirate`. A specific preset must satisfy every selected procedure. Experimental timing is restricted to experimental procedures. |
| `initial_state`, `ambient_temperature_c`, `ambient_pressure_pa` | Cold `OFF` only. Leave both ambient values null for procedure defaults. Explicit values must match each selected challenge. |
| `seeds`, `repetitions` | Use unique nonnegative integer seeds and a positive repetition count. Omission of the catalogue reference seed 0 leaves a sensitivity study with incomplete formal coverage. |
| `output` | Defaults to `~/Mini-FADEC Data/campaigns` or `$MINI_FADEC_DATA_DIR/campaigns` when configured. A UTC timestamp, campaign ID and random suffix identify a fresh directory. |

`validate`, `run` and `test` accept `--profile`, `--plant`, `--software`,
`--scheduler`, `--seed` (repeatable), `--repeat` and `--output` overrides.
`test` takes a single catalogue ID. A public-data profile passing a software
procedure retains its [evidence limitations](../configuration/real_engine_profiles.md).

## Verdict policy

Execution records what happened to the procedure. A completed execution can
fail a check or lack evidence. A failed action or scenario timeout blocks
success even if no individual threshold violation was observed. Campaign
execution is `COMPLETED`, `INCOMPLETE` or `CANCELLED`.

- A mandatory check needs a valid observation, the specified window and
  successful execution. Missing data, missing actions, insufficient dwell
  or a numerical guard invalidate affected positive evidence. An assumed
  thermal rise cap blocks a peak-temperature pass. Observed failures remain
  visible. See the [model capability matrix](model_suitability.md).
- Evaluator exceptions, malformed outcomes and recording errors are `ERROR`.
  Only controlled excluded plant or profile lists with an explicit reason
  can produce `NOT_APPLICABLE`. An evaluator cannot grant itself an exclusion.
  The formal trace also requires catalogue applicability and its rationale.
- `CRITICAL`, `MAJOR`, `MINOR` and non-warning `INFO` checks are mandatory.
  An explicitly warning-only `INFO` failure or unavailable observation remains
  visible without failing the scenario. An evaluator error always blocks a pass.
  These project criticalities make no development assurance level assignment.
- Mandatory `NOT_EVALUATED`, empty check sets and incomplete traces block
  `PASS`. At aggregation, `ERROR` takes priority over `FAIL`, then
  `CANCELLED`. All exclusions give `NOT_APPLICABLE`. All unrun evidence gives
  `NOT_RUN`. Otherwise every applicable check must pass or the result is
  `INCOMPLETE`. Campaign scope includes every execution and selected test.
- For completed deterministic repetitions of one scenario and seed the manager
  compares normalized outcomes and hashes of snapshots, telemetry and events.
  A discrepancy is an error. Durations on the host are diagnostic only.

| Execution command exit | Meaning |
|---|---|
| 0 | PASS in selected scope |
| 1 | FAIL |
| 2 | ERROR, invalid configuration or unreadable evidence |
| 3 | INCOMPLETE or no applicable passing scope |
| 130 | CANCELLED without an overriding error or failure |

`inspect` and `report` return success when inspection succeeds, including for
a package recording a failed campaign. Use the saved verdict for assessment.

## Evidence package

`manifest.json` and `summary.json` carry schema version 1.0. Paths inside
the campaign summary and Markdown links are relative. A run's original filesystem
paths remain in its JSON for provenance. Treat the whole package as a unit
when moving it. Use a local filesystem supporting hard links for publication.
Each run stages the reports before linking them into its directory and
finalizing the metadata. A report write failure retains the raw recording.

| Artifact | Contents |
|---|---|
| `manifest.json` | Start time, Git revision and dirty state when available, Python, platform, dependency versions, engine, calibration, fidelity, plant assumptions and version, scheduler definitions, tests and planned executions |
| `campaign.json` | Resolved replay inputs including overrides |
| `baseline.json`, `catalog.json`, `scenarios.json` | Controlled definitions and planned procedure templates |
| `source.zip` | Simulation Python sources, dependency inputs and project configuration. The [test scripts](../../simulation/test_cases/README.md) are captured when the process loads them so later edits do not change the recorded procedure. |
| `runs/run-NNNN/<run>/` | One isolated run with effective `scenario.json`, `metadata.json`, `requirements.json`, `report.md`, `snapshots.csv`, `telemetry.csv` and `events.csv` when recording succeeds |
| `summary.json`, `matrix.csv`, `report.md` | Per-execution and per-test outcomes, baseline coverage, measured values, criteria, limits, margins where defined, diagnostics and evidence links |
| `checksums.json` | SHA-256 inventory written last. Detects missing or changed files. Provides no signer identity or authentication. |

The trace joins each baseline ID and method to the actual case, scenario,
configuration, evaluator, artifact and verdict. Filter `matrix.csv` by
`requirement` to follow an objective or by `execution_id` and `evaluator` to
trace a measurement back to its objectives. An implementation label describes
availability only. `executed` means at least one linked run produced a directory.
A formal pass needs all applicable links. An unselected requirement may have
partial evidence from a shared procedure. Keep `evaluator_status`,
`evidence_status` and `requirement_verdict` separate when importing the CSV.

## Inspect and reproduce

Use the path printed by `run`. These commands choose the latest local standard
package when several exist.

```bash
data="${MINI_FADEC_DATA_DIR:-$HOME/Mini-FADEC Data}"
package=$(ls -dt "$data"/campaigns/*_standard_* | head -n 1)
package=$(cd "$package" && pwd)
python -m simulation.campaigns inspect "$package"
python -m simulation.campaigns inspect "$package" --json
python -m simulation.campaigns report "$package"
python -m simulation.campaigns run "$package/campaign.json" --output "$data/replay"
```

The last command uses current sources. For the recorded implementation,
inspect the manifest first and use a trusted archive, a matching Python
runtime and the recorded dependencies. From the same shell with the virtual
environment active, extract into a fresh temporary directory.

```bash
scratch=$(mktemp -d)
python -m zipfile -e "$package/source.zip" "$scratch"
(
  cd "$scratch" &&
  python -m simulation.campaigns run "$package/campaign.json" --output "$scratch/replay"
)
```

Compare matching scenario, scheduler, seed and repetition rows, check results
and SHA-256 values of each CSV stream. Run names, timestamps, host durations
and Git discovery can differ. The archive excludes the virtual environment,
Git history and external measurement data. Cross-platform floating point
identity is unproven. For plots see [failure investigation](workbench.md).
