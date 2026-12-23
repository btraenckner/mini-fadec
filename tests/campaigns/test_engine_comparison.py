"""Verify the comparison with genuine scheduler releases and campaign evidence."""

from io import BytesIO

from simulation.campaigns.evidence import read_object
from simulation.tools.compare_engines import compare, comparison_figure


def test_fixed_controller_meets_speed_requirements_only_on_the_baseline(tmp_path):
    baseline, comparison = compare(tmp_path)
    assert baseline.target == comparison.target == 48_750
    assert baseline.thrust == 1_100 and comparison.thrust == 550
    assert baseline.seconds[0] < 0.01 and comparison.seconds[0] < 0.01
    assert baseline.seconds[-1] >= 9.99 and comparison.seconds[-1] >= 9.99
    for speed_id in ("FADEC-SPD-001", "FADEC-SPD-002", "FADEC-SPD-003"):
        first, second = baseline.checks[speed_id], comparison.checks[speed_id]
        assert first["requirement_verdict"] == "PASS"
        assert second["requirement_verdict"] == "FAIL"
        assert first["upper"] == second["upper"]
        assert first["tolerance"] == second["tolerance"]
    assert comparison.checks["FADEC-SPD-001"]["measured"] == 21_500
    assert max(baseline.rpm) < 1.03 * baseline.target
    assert max(comparison.rpm) > 1.03 * comparison.target
    assert not read_object(baseline.directory / "manifest.json")["compatibility_issues"]
    assert read_object(comparison.directory / "manifest.json")["compatibility_issues"]
    assert "SIL comparison only" in (comparison.directory / "report.md").read_text()
    pdf = BytesIO()
    comparison_figure(baseline, comparison).savefig(pdf, format="pdf")
    assert pdf.getvalue().startswith(b"%PDF")
