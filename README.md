# Mini-FADEC

Mini-FADEC is a modular learning and development platform for embedded control systems, real-time software, simulation, and experimental gas turbine control.

The project is developed step by step, beginning with software engineering fundamentals and Python-based simulations before progressing toward embedded hardware, hardware-in-the-loop testing, and a stationary small gas turbine test bench.

## Interactive 3D engine

Explore a JetCat P1000-PRO cutaway driven by the existing PathSim backend.
Select the rotor speed and exhaust temperature probes, change the simulated
throttle, or inject a sensor fault.

```sh
python -m pip install -r requirements-dev.txt
python -m simulation.examples.engine_3d
```

Open [http://127.0.0.1:3000/](http://127.0.0.1:3000/) in a WebGL 2 browser.
See the [viewer guide and modelling limits](docs/pathsim/engine_3d.md)
or [download the static 3D cutaway](results/jetcat_p1000_cutaway.glb).
The interior and probe positions are schematic.

[![JetCat P1000-PRO simulation](results/engine_3d.png)](docs/pathsim/engine_3d.md)

## Project Objectives

* Learn professional software development with Git and GitHub
* Develop dynamic system models in Python
* Implement and test reusable control algorithms
* Learn embedded C and STM32 development
* Introduce real-time software and communication interfaces
* Build software-in-the-loop and hardware-in-the-loop test environments
* Develop a modular FADEC-like control architecture
* Integrate a safe, stationary experimental small gas turbine test bench

## Development Approach

The project follows an incremental and safety-oriented development process:

1. Development environment and version control
2. Python simulation framework
3. Dynamic system modelling
4. Closed-loop control simulation
5. Embedded C fundamentals
6. STM32 hardware integration
7. Real-time execution and communication
8. BLDC motor test bench
9. Hardware-in-the-loop testing
10. Experimental stationary gas turbine control

Simulation and low-power demonstrators are used before safety-critical hardware is introduced.

## Repository Structure


mini-fadec/
├── docs/          Project documentation and engineering decisions
├── embedded/      Embedded firmware and hardware-related software
├── simulation/    Dynamic models, controllers, and simulations
├── tests/         Automated software and integration tests
├── .gitignore
└── README.md


## Current Status

**Milestone:** Project Foundation v0.1

Current activities:

* Setting up the development environment
* Learning Git and GitHub
* Establishing the repository structure
* Preparing the Python simulation environment

The selectable PathSim plant backend and its learning examples are documented
in [docs/pathsim/overview.md](docs/pathsim/overview.md).

Selectable public-data engine examples and their explicit modelling
limitations are documented in
[docs/configuration/real_engine_profiles.md](docs/configuration/real_engine_profiles.md).

The draft requirements baseline and its current verification trace are defined
in [docs/requirements/fadec_control_requirements.md](docs/requirements/fadec_control_requirements.md)
and [docs/verification/requirements_traceability_matrix.md](docs/verification/requirements_traceability_matrix.md).
The corresponding formal procedures are indexed in
[docs/verification/test_case_catalog.md](docs/verification/test_case_catalog.md).

## Safety Notice

This project is intended for educational and experimental purposes.

Motors, propellers, batteries, fuel systems, pumps, power electronics, and gas turbines can cause severe injury, fire, or property damage. Hardware testing must use suitable mechanical protection, independent emergency shutdown systems, fire protection, and controlled test conditions.

Safety-critical protection must never rely exclusively on software.

## License

A project license has not yet been selected.
