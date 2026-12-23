# Requirements Traceability Matrix

## Baseline

- Baseline: `MINI-FADEC-CONTROL-REQ`
- Version: `0.1.0`
- Status: `DRAFT`
- Machine-readable source: `simulation/verification/baseline.py`

`IMPLEMENTED` means an existing deterministic scenario and one or more
post-run evaluators are linked. It does not mean that the requirement has
passed for every engine profile. Test implementation status comes from
`MINI-FADEC-TEST-CASES` version `0.3.0`: `PARTIAL_AUTOMATION` is not accepted as
complete formal evidence. In particular, the ambient scenarios verify SIL
input propagation and bounded behavior but not physical ambient sensitivity.

## Achieved coverage

This index describes the plan. For the actual verification result, use the
[package matrix](campaigns.md#evidence-package) and `summary.json`. The join
in `simulation/verification/trace.py` resolves only evaluators present in each
linked scenario and checks both directions of the catalogue trace.
The 26 structural links include one partially automated case, so at most 25
requirements currently have fully implemented procedures. Execution counts
alone cannot distinguish failure, incomplete evidence or an excluded case.
Compare identical objectives across configurations using separate packages.

## Planned coverage

| Baseline requirement | Formal test | Test implementation | Existing scenario | Executable evidence | Coverage |
|---|---|---|---|---|---|
| `FADEC-OPS-001` | `TC-OPS-001` | EXECUTABLE_SCENARIO | `SCN-NORMAL-001` | `REQ-NORMAL-STATE-SEQUENCE`<br>`REQ-NORMAL-NO-FAULT` | IMPLEMENTED |
| `FADEC-OPS-002` | `TC-OPS-001` | EXECUTABLE_SCENARIO | `SCN-NORMAL-001` | `REQ-NORMAL-IDLE-TIME` | IMPLEMENTED |
| `FADEC-OPS-003` | `TC-OPS-002` | EXECUTABLE_SCENARIO | `SCN-NORMAL-001`<br>`SCN-TRANSIENT-002` | `REQ-NORMAL-SHUTDOWN-TIME`<br>`REQ-DECEL-SHUTDOWN` | IMPLEMENTED |
| `FADEC-OPS-004` | `TC-OPS-003` | EXECUTABLE_SCENARIO | `SCN-OPS-003` | `REQ-OPS-RESET-INTERLOCK` | IMPLEMENTED |
| `FADEC-START-001` | `TC-START-001` | EXECUTABLE_SCENARIO | `SCN-START-001` | `REQ-START-HOT-FUEL-CUTOFF` | IMPLEMENTED |
| `FADEC-START-002` | `TC-START-002` | EXECUTABLE_SCENARIO | `SCN-START-002` | `REQ-START-HUNG-TIMEOUT` | IMPLEMENTED |
| `FADEC-SPD-001` | `TC-SPD-001` | EXECUTABLE_SCENARIO | `SCN-SPD-001` | `REQ-SPD-THROTTLE-SCHEDULE` | IMPLEMENTED |
| `FADEC-SPD-002` | `TC-SPD-002` | EXECUTABLE_SCENARIO | `SCN-TRANSIENT-001` | `REQ-TRANSIENT-SETTLING` | IMPLEMENTED |
| `FADEC-SPD-003` | `TC-SPD-002` | EXECUTABLE_SCENARIO | `SCN-TRANSIENT-001` | `REQ-TRANSIENT-OVERSHOOT` | IMPLEMENTED |
| `FADEC-ACT-001` | `TC-ACT-001` | EXECUTABLE_SCENARIO | `SCN-NORMAL-001`<br>`SCN-TRANSIENT-001`<br>`SCN-TRANSIENT-002`<br>`SCN-FAULT-001`<br>`SCN-FAULT-002`<br>`SCN-PROT-001`<br>`SCN-PROT-002` | `REQ-NORMAL-FUEL-BOUNDS`<br>`REQ-TRANSIENT-FUEL-BOUNDS`<br>`REQ-DECEL-FUEL-BOUNDS`<br>`REQ-RPM-FUEL-BOUNDS`<br>`REQ-EGT-FUEL-BOUNDS`<br>`REQ-SOFT-FUEL-BOUNDS`<br>`REQ-HARD-FUEL-BOUNDS` | IMPLEMENTED |
| `FADEC-ACT-002` | `TC-ACT-002` | EXECUTABLE_SCENARIO | `SCN-NORMAL-001`<br>`SCN-PROT-002` | `REQ-NORMAL-OFF-FUEL`<br>`REQ-HARD-FAULT-FUEL` | IMPLEMENTED |
| `FADEC-ACT-003` | `TC-ACT-003` | EXECUTABLE_SCENARIO | `SCN-NORMAL-001` | `REQ-NORMAL-RUNNING-STARTER` | IMPLEMENTED |
| `FADEC-EGT-001` | `TC-EGT-001` | EXECUTABLE_SCENARIO | `SCN-PROT-003` | `REQ-EGT-LIMITER-CHARACTERISTIC` | IMPLEMENTED |
| `FADEC-EGT-002` | `TC-EGT-002` | EXECUTABLE_SCENARIO | `SCN-NORMAL-001`<br>`SCN-TRANSIENT-001`<br>`SCN-TRANSIENT-002` | `REQ-NORMAL-TRUE-EGT-LIMIT`<br>`REQ-TRANSIENT-TRUE-EGT-LIMIT`<br>`REQ-DECEL-TRUE-EGT-LIMIT` | IMPLEMENTED |
| `FADEC-ACC-001` | `TC-ACC-001` | EXECUTABLE_SCENARIO | `SCN-TRANSIENT-001` | `REQ-TRANSIENT-ACCEL-LIMITER`<br>`REQ-TRANSIENT-ACCEL-LIMIT` | IMPLEMENTED |
| `FADEC-DEC-001` | `TC-DEC-001` | EXECUTABLE_SCENARIO | `SCN-TRANSIENT-002` | `REQ-DECEL-LIMITER`<br>`REQ-DECEL-SHUTDOWN` | IMPLEMENTED |
| `FADEC-OVS-001` | `TC-OVS-001` | EXECUTABLE_SCENARIO | `SCN-PROT-001` | `REQ-SOFT-OVERSPEED-EVENT`<br>`REQ-SOFT-OVERSPEED-FUEL`<br>`REQ-SOFT-NO-HARD-CUTOFF`<br>`REQ-SOFT-NO-FAULT` | IMPLEMENTED |
| `FADEC-OVS-002` | `TC-OVS-002` | EXECUTABLE_SCENARIO | `SCN-PROT-002` | `REQ-HARD-OVERSPEED-EVENT`<br>`REQ-HARD-CRITICAL-REQUEST`<br>`REQ-HARD-FUEL-CUTOFF`<br>`REQ-HARD-FAULT` | IMPLEMENTED |
| `FADEC-PROT-001` | `TC-PROT-001` | EXECUTABLE_SCENARIO | `SCN-PROT-003`<br>`SCN-PROT-002` | `REQ-PROT-ARBITRATION-CONCURRENT`<br>`REQ-HARD-ARBITRATION-CUTOFF` | IMPLEMENTED |
| `FADEC-SENS-001` | `TC-SENS-001` | EXECUTABLE_SCENARIO | `SCN-FAULT-001`<br>`SCN-FAULT-002` | `REQ-RPM-NO-TRUTH-FALLBACK`<br>`REQ-EGT-NO-TRUTH-FALLBACK` | IMPLEMENTED |
| `FADEC-SENS-002` | `TC-SENS-002` | EXECUTABLE_SCENARIO | `SCN-FAULT-001` | `REQ-RPM-HEALTH`<br>`REQ-RPM-FAULT-RESPONSE`<br>`REQ-RPM-FUEL-CUTOFF`<br>`REQ-RPM-FAULT-FUEL` | IMPLEMENTED |
| `FADEC-SENS-003` | `TC-SENS-003` | EXECUTABLE_SCENARIO | `SCN-FAULT-002` | `REQ-EGT-HEALTH`<br>`REQ-EGT-FAULT-RESPONSE`<br>`REQ-EGT-FUEL-CUTOFF`<br>`REQ-EGT-FAULT-FUEL` | IMPLEMENTED |
| `FADEC-SENS-004` | `TC-SENS-004` | EXECUTABLE_SCENARIO | `SCN-SENS-004`<br>`SCN-SENS-005` | `REQ-RPM-FAULT-MATRIX`<br>`REQ-EGT-FAULT-MATRIX` | IMPLEMENTED |
| `FADEC-SCH-001` | `TC-SCH-001` | EXECUTABLE_SCENARIO | `SCN-SCHED-001`<br>`SCN-SCHED-002`<br>`SCN-SCHED-003`<br>`SCN-SCHED-004` | `REQ-SCHED-001-NO-MISSED-RELEASES`<br>`REQ-SCHED-002-NO-MISSED-RELEASES`<br>`REQ-SCHED-003-NO-MISSED-RELEASES`<br>`REQ-SCHED-004-NO-MISSED-RELEASES` | IMPLEMENTED |
| `FADEC-SCH-002` | `TC-SCH-002` | EXECUTABLE_SCENARIO | `SCN-SCHED-001`<br>`SCN-SCHED-002`<br>`SCN-SCHED-003`<br>`SCN-SCHED-004` | `REQ-SCHED-001-ORDER`<br>`REQ-SCHED-001-SENSOR-COUNT`<br>`REQ-SCHED-002-ORDER`<br>`REQ-SCHED-002-SENSOR-COUNT`<br>`REQ-SCHED-003-ORDER`<br>`REQ-SCHED-003-SENSOR-COUNT`<br>`REQ-SCHED-004-ORDER`<br>`REQ-SCHED-004-SENSOR-COUNT` | IMPLEMENTED |
| `FADEC-ENV-001` | `TC-ENV-001` | PARTIAL_AUTOMATION | `SCN-ENV-001`<br>`SCN-ENV-002`<br>`SCN-ENV-003` | `REQ-ENV-001-AMBIENT`<br>`REQ-ENV-002-AMBIENT`<br>`REQ-ENV-003-AMBIENT` | IMPLEMENTED |

## Coverage summary

| Status | Count |
|---|---:|
| Implemented trace | 26 |
| Partial trace | 0 |
| Planned gap | 0 |
| Total baseline requirements | 26 |

| Test implementation status | Count |
|---|---:|
| Executable scenario | 23 |
| Partial automation | 1 |
| Planned | 0 |
| Total formal test cases | 24 |

Both summaries are structural counts, not verification results. The remaining
partial test case is the ambient campaign: controlled SIL challenge points now
exist, but a validated ambient-sensitive plant is still required before the
physical operating-envelope requirement can be claimed as satisfied.
