"""Recorded samples and native release rates are retained in offline views."""

import json

import matplotlib.pyplot as plt
import numpy as np
import pytest

from simulation.application.factory import create_application
from simulation.scheduling.presets import get_scheduler_preset
from simulation.telemetry.recorder import RunRecorder, RunRecorderParameters
from simulation.tools.analysis import differences, load_recording
from simulation.tools.comparison import comparison_figure, export_plot
from simulation.tools.plot_run import main


def _record(path, preset="nominal-multirate", complete=True):
    service = create_application(
        recorder=RunRecorder(RunRecorderParameters(base_directory=path)),
        scheduler_config=get_scheduler_preset(preset),
    )
    folder = service.start_recording("comparison")
    service.request_start()
    for _ in range(20):
        service.step()
    service.stop_recording(completed=complete)
    return folder


def test_read_native_rate_comparison_and_export(tmp_path):
    a = load_recording(_record(tmp_path))
    b = load_recording(_record(tmp_path, "single-rate", False))
    assert a.period_s == pytest.approx(0.05)
    assert b.period_s == pytest.approx(0.001)
    assert "Incomplete recording" in b.warnings
    assert "sample_period_s" in differences([a, b])
    assert np.isnan(a.values("measured_rotor_speed_rpm")[0])
    fig = comparison_figure(
        [a, b], ["measured_rotor_speed_rpm"], align_event="STARTUP_REQUESTED"
    )
    for record, line in zip((a, b), fig.axes[0].lines):
        assert np.allclose(
            line.get_xdata(), record.times - record.origin("STARTUP_REQUESTED#1")
        )
        assert len(line.get_ydata()) == len(record.times)
    path = tmp_path / "plot.png"
    export_plot(fig, path)
    assert path.stat().st_size
    with pytest.raises(FileExistsError):
        export_plot(fig, path)
    plt.close(fig)
    main([str(a.directory), str(b.directory), "--list", "--events"])


def test_missing_units_events_and_signals_are_explicit(tmp_path):
    path = _record(tmp_path)
    data = json.loads((path / "metadata.json").read_text())
    data["signal_units"]["rotor_speed_rpm"] = "rad/s"
    data["telemetry_sample_count"] += 1
    (path / "metadata.json").write_text(json.dumps(data))
    run = load_recording(path)
    assert run.warnings
    with pytest.raises(ValueError, match="units"):
        run.values("rotor_speed_rpm")
    assert np.isfinite(run.values("plant_effective_fuel")).any()
    # Archived recordings without the PathSim channel remain reviewable.
    run.signals.pop("plant_effective_fuel")
    with pytest.raises(ValueError, match="lacks usable samples"):
        run.values("plant_effective_fuel")
    with pytest.raises(ValueError, match="no event"):
        run.origin("STARTUP_REQUESTED#2")
    with pytest.raises(ValueError, match="no result"):
        run.checks("REQ-MISSING")
