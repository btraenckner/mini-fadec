"""Compare two pressure inputs to the JetCat plant."""

import matplotlib.pyplot as plt

from simulation.core.types import AmbientConditions
from simulation.examples.pathsim._commands import actuator_schedule
from simulation.plants.factory import create_engine_plant
from simulation.paths import example_plot
from simulation.ui.design import T, plot_style


def main() -> None:
    """Run the same open-loop sequence at two pressures."""

    time_step_s = 0.01
    duration_s = 20.0
    environments = (AmbientConditions(), AmbientConditions(pressure_pa=80_000.0))
    labels = ("ISA sea level", "80 kPa pressure challenge")
    colors = T.series[:2]
    traces: list[dict[str, list[float]]] = []

    for ambient in environments:
        plant = create_engine_plant(initial_ambient=ambient)
        trace = {
            "fuel": [],
            "effective_fuel": [],
            "speed": [],
            "egt": [],
            "thrust": [],
        }
        for index in range(int(duration_s / time_step_s)):
            time_s = index * time_step_s
            command = actuator_schedule(time_s)
            outputs = plant.step(command, ambient, time_step_s)
            diagnostics = plant.get_diagnostics()
            commanded_fuel = command.fuel_command if command.fuel_enabled else 0.0
            trace["fuel"].append(commanded_fuel)
            trace["effective_fuel"].append(
                diagnostics.pathsim.effective_fuel
                if diagnostics.pathsim is not None
                else commanded_fuel
            )
            trace["speed"].append(plant.state.rotor_speed_rpm)
            trace["egt"].append(plant.state.exhaust_temperature_c)
            trace["thrust"].append(outputs.estimated_thrust_n)
        traces.append(trace)

    times_s = [
        (index + 1) * time_step_s for index in range(int(duration_s / time_step_s))
    ]
    figure, axes = plt.subplots(5, 1, sharex=True, figsize=(11, 12))
    quantities = (
        ("fuel", "Fuel command [-]"),
        ("effective_fuel", "Effective fuel [-]"),
        ("speed", "Rotor speed [rpm]"),
        ("egt", "EGT [°C]"),
        ("thrust", "Thrust [N]"),
    )
    for axis, (quantity, ylabel) in zip(axes, quantities):
        for trace, label, color in zip(traces, labels, colors):
            axis.plot(
                times_s,
                trace[quantity],
                label=label,
                color=color,
                linestyle="-" if color == colors[0] else "--",
            )
        axis.set_ylabel(ylabel)
        axis.grid(True)
    axes[0].legend(ncols=2)
    axes[-1].set_xlabel("Time [s]")
    figure.suptitle(
        "JetCat P1000-PRO pressure sensitivity\n"
        "Only the static thrust estimate has a pressure correction."
    )
    plot_style(figure)
    figure.tight_layout()

    result_path = example_plot("pathsim/03_compare_plant_models.png")
    figure.savefig(result_path, dpi=150)
    print(f"Saved {result_path}")
    plt.show()


if __name__ == "__main__":
    main()
