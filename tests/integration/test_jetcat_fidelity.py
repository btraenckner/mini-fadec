"""Regression checks against public JetCat data at static ISA conditions."""

import pytest

from simulation.tools.jetcat_fidelity import measure_steps


def test_closed_loop_isa_endpoints_and_step_times():
    result = measure_steps()
    for idle in (result.idle, result.return_to_idle):
        assert idle.state == "IDLE"
        assert idle.rpm == pytest.approx(19_000, rel=0.02)
        assert idle.thrust_n == pytest.approx(45, rel=0.03)
        assert idle.fuel_ml_min == pytest.approx(550, rel=0.02)
    assert result.full.state == "RUNNING"
    assert result.full.rpm == pytest.approx(61_500, rel=0.01)
    assert result.full.thrust_n == pytest.approx(1_100, rel=0.02)
    assert result.full.fuel_ml_min == pytest.approx(3_200, rel=0.01)
    # Local regression bands around approximate transitions. JetCat does
    # not give a tolerance or a crossing convention for its 5 s figures.
    assert result.acceleration_s == pytest.approx(5, abs=1)
    assert result.deceleration_s == pytest.approx(5, abs=1)
    assert result.idle.egt_c < result.full.egt_c < 700
    assert result.peak_egt_c < 720
    assert result.peak_rpm <= 66_420
    assert not result.numerical_guards
    assert not result.saturations
