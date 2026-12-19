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

## Current scope

This decision continues to describe the first-order reference. The selectable
[nonlinear candidate](../pathsim/overview.md) also models effective fuel lag.
Both implementations use the common plant interface and the same logical
time authority.
