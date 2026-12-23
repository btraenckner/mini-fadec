"""Model capabilities required by the controlled software objectives."""

from dataclasses import dataclass

from simulation.plants.types import PlantModelKind
from simulation.verification.test_cases import TestCaseSpecification


@dataclass(frozen=True)
class Capability:
    objective: str
    scope: str
    gap: str = ""


# Domain keys are controlled by the test catalogue. Fail closed for a new domain.
_OBJECTIVES = {
    "OPS": "Operating sequence, rotor run-up and coast-down",
    "START": "Ignition, simulated delivery loss and validated EGT stimulus",
    "SPD": "Speed feedback, closed-loop transient and demand schedule",
    "ACT": "Requested and applied commands across operating modes",
    "EGT": "Thermal response and independently injected sensor sweep",
    "ACC": "Spool response and validated acceleration estimate",
    "DEC": "Command slew, shutdown and rotor decay",
    "OVS": "Validated overspeed stimulus and cutoff",
    "PROT": "Concurrent limiter candidates and final arbitration",
    "SENS": "Sensor effects, injected faults, validation and recovery",
    "SCH": "Deterministic held inputs and scheduler releases",
    "ENV": "Temperature and pressure propagation and finite outputs",
}


def capability(case: TestCaseSpecification, plant: PlantModelKind) -> Capability:
    domain = case.test_case_id.split("-")[1]
    if domain not in _OBJECTIVES:
        return Capability(case.title, "Unassessed", "Model suitability review required")
    if plant is not PlantModelKind.PATHSIM_GREYBOX_V1:
        return Capability(_OBJECTIVES[domain], "Unassessed", "Unsupported plant")
    if domain == "ENV":
        return Capability(
            _OBJECTIVES[domain],
            "Synthetic challenge points only",
            "No validated ambient response, approved corners or complete critical sweep",
        )
    scope = "JetCat public-data PathSim grey-box with fixed P1000-PRO FADEC"
    return Capability(_OBJECTIVES[domain], scope)
