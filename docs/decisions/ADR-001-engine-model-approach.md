# ADR 001 — Engine model

The initial two-state model has been superseded. Phase 2 uses one
[JetCat PathSim model](../pathsim/overview.md), adding effective fuel lag
to shaft speed and EGT. The project scheduler retains time authority.
The [integrated findings](../verification/integrated_findings.md)
explain the decision and its limits.

## Original decision

Decision:
Use a two-state grey-box engine model.

Reason:
The model shall support controller development with minimal complexity
and limited publicly available engine data.

States:
- rotor speed
- exhaust gas temperature

Excluded:
- detailed compressor maps
- combustion chemistry
- spool-resolved thermodynamics
