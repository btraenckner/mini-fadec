> Historical note: this file records the initial engine-model requirements
> from the project foundation. It is not the current control-software
> acceptance baseline. The JetCat 19,000–61,500 rpm schedule supersedes EMR-001
> and the start/shutdown model supersedes EMR-006. Current requirements are in
> [fadec_control_requirements.md](fadec_control_requirements.md).

EMR-001:
The engine model shall represent the rotor speed between
39,000 rpm and 128,000 rpm.

EMR-002:
The engine model shall represent exhaust gas temperature.

EMR-003:
The engine model shall use a normalized fuel command as input.

EMR-004:
The engine model shall estimate thrust from rotor speed.

EMR-005:
The initial model shall require only rotor-speed and exhaust-
temperature feedback for closed-loop control.

EMR-006:
The initial model shall represent running operation only;
start and shutdown sequences are excluded.
