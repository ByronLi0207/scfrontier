import csv
import math
from fractions import Fraction
from pathlib import Path

import pytest

from scfrontier.cli import main


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "transit-ridership.csv"
TRANSIT = [str(EXAMPLE), "--treated", "harbor", "--fit-end", "2025-02",
           "--post", "2025-04", "2025-06", "--decline", "south line"]


def test_exported_series_matches_analytic_minimax_fit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    output = tmp_path / "series.csv"
    assert main(TRANSIT + ["--slack", "3", "--export-series", str(output)]) == 0

    # If w is the North Line weight, the two fit gaps are -90 + 400w
    # and -110 + 400w. Their absolute maximum is minimized where the
    # two gaps have opposite signs and equal magnitudes.
    north_weight = Fraction(90 + 110, 2 * 400)
    panel = [
        ("2025-01", "fit", 1310, 1000, 1400),
        ("2025-02", "fit", 1390, 1100, 1500),
        ("2025-03", "unused", 1510, 1200, 1600),
        ("2025-04", "post", 1640, 1300, 1700),
        ("2025-05", "unused", 1650, 1400, 1800),
        ("2025-06", "post", 1850, 1500, 1900),
    ]
    with output.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert [(row["period"], row["phase"]) for row in rows] == [
        (period, phase) for period, phase, *_ in panel
    ]
    for row, (_, _, treated, north, south) in zip(rows, panel):
        synthetic = north * north_weight + south * (1 - north_weight)
        assert float(row["treated"]) == treated
        assert float(row["synthetic"]) == pytest.approx(synthetic)
        assert float(row["gap"]) == pytest.approx(treated - synthetic)

    post_mean = sum(float(row["gap"]) for row in rows if row["phase"] == "post") / 2
    assert post_mean == pytest.approx(45)
    assert f"Gap at one best fit (treated minus synthetic): {post_mean:+.3f}" in capsys.readouterr().out


def test_default_report_distinguishes_an_exported_fit_from_the_gap_range(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    panel = tmp_path / "tie.csv"
    panel.write_text(
        "month,Harbor,South,North\n"
        "2025-01,1000,1000,1000\n"
        "2025-02,1200,1200,1200\n"
        "2025-03,1300,1300,1300\n"
        "2025-04,1400,1200,1600\n"
        "2025-05,1500,1300,1700\n",
        encoding="utf-8",
    )
    output = tmp_path / "tie-fit.csv"
    assert main([str(panel), "--treated", "Harbor", "--fit-end", "2025-03",
                 "--post", "2025-04", "2025-05", "--decline", "South",
                 "--export-series", str(output)]) == 0
    with output.open(newline="", encoding="utf-8") as handle:
        post_gaps = [float(row["gap"]) for row in csv.DictReader(handle) if row["phase"] == "post"]
    report = capsys.readouterr().out
    assert report.startswith("A gap of zero is possible")
    assert "Without spillover, the gap ranges from -200.000 to +200.000" in report
    assert f"Wrote series for one best fit to {output}" in report
    assert len(post_gaps) == 2
    post_mean = sum(post_gaps) / len(post_gaps)
    assert f"Gap at one best fit (treated minus synthetic): {post_mean:+.3f}" in report


def test_export_uses_the_log_index_scale(tmp_path: Path) -> None:
    panel = tmp_path / "panel.csv"
    panel.write_text("period,Harbor,North\nJan,100,200\nFeb,120,220\n", encoding="utf-8")
    output = tmp_path / "series.csv"
    assert main([str(panel), "--treated", "Harbor", "--fit-end", "Jan",
                 "--post", "Feb", "--log-index", "Jan", "--export-series", str(output)]) == 0

    with output.open(newline="", encoding="utf-8") as handle:
        fit, post = csv.DictReader(handle)
    assert float(fit["gap"]) == 0
    assert float(post["treated"]) == pytest.approx(100 * math.log(1.2))
    assert float(post["synthetic"]) == pytest.approx(100 * math.log(1.1))
    assert float(post["gap"]) == pytest.approx(100 * math.log(12 / 11))


def test_export_preserves_a_small_gap_on_a_large_baseline(tmp_path: Path) -> None:
    baseline = 2**50
    panel = tmp_path / "panel.csv"
    panel.write_text(
        f"period,Harbor,North,South\n"
        f"Jan,{baseline + 2},{baseline + 1},{baseline + 3}\n"
        f"Feb,{baseline + 1}.25,{baseline + 1},{baseline + 1}.25\n",
        encoding="utf-8",
    )
    output = tmp_path / "series.csv"
    assert main([str(panel), "--treated", "Harbor", "--fit-end", "Jan",
                 "--post", "Feb", "--export-series", str(output)]) == 0

    with output.open(newline="", encoding="utf-8") as handle:
        _, post = csv.DictReader(handle)
    # The fit is exactly half of each donor. Half of the quarter-unit
    # post-period difference is smaller than a step between adjacent levels.
    assert float(post["gap"]) == 0.125


def test_export_keeps_an_existing_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    output = tmp_path / "series.csv"
    output.write_text("previous analysis\n", encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main(TRANSIT + ["--export-series", str(output)])
    assert error.value.code == 2
    assert "File exists" in capsys.readouterr().err
    assert output.read_text(encoding="utf-8") == "previous analysis\n"


@pytest.mark.parametrize("with_export", [False, True])
@pytest.mark.parametrize("periods", [["2025-04", "2025-04"], ["2025-04", "--post", "2025-04"]])
def test_requires_distinct_post_periods(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], with_export: bool, periods: list[str],
) -> None:
    output = tmp_path / "series.csv"
    args = TRANSIT[:TRANSIT.index("--post")] + ["--post", *periods]
    if with_export:
        args += ["--export-series", str(output)]
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 2
    capture = capsys.readouterr()
    assert "list each --post period once" in capture.err
    assert capture.out == ""
    assert not output.exists()
