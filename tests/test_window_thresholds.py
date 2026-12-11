import csv
import math
from fractions import Fraction
from pathlib import Path

import pytest

from scfrontier.cli import main


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_include_threshold_reports_each_transfer_tonnage_window(tmp_path: Path) -> None:
    report = tmp_path / "transfer.csv"
    assert main([str(EXAMPLES / "weekly-transfer-tonnage.csv"), "--treated", "Pilot Transfer",
                 "--fit-end", "2026-10-25", "--windows", str(EXAMPLES / "weekly-transfer-windows.csv"),
                 "--rise", "Bypass Transfer", "--units", "tonnes/week", "--spillover-caps", "0", "20", "50",
                 "--include-threshold", "--export-scenarios", str(report)]) == 0
    with report.open(encoding="utf-8-sig", newline="") as handle:
        assert [
            (row["Window"], row["Minimum spillover cap for zero"], row["Highest gap"], row["Includes zero"])
            for row in csv.DictReader(handle)
        ] == [
            ("Early", "20.0", "-10.0", "No"),
            ("Early", "20.0", "0.0", "Yes"),
            ("Early", "20.0", "15.0", "Yes"),
            ("Latest", "48.0", "-24.0", "No"),
            ("Latest", "48.0", "-14.0", "No"),
            ("Latest", "48.0", "1.0", "Yes"),
        ]


@pytest.mark.parametrize("extension", ["csv", "md"])
def test_window_threshold_rounds_up_per_window_with_one_training_row(tmp_path: Path, extension: str) -> None:
    panel = tmp_path / "tonnage.csv"
    panel.write_text(
        "Week,Main,Éast\r\n2026-11-01,1,1\r\n2026-11-08,1,1\r\n2026-11-15,1,1\r\n2026-11-22,1,2\r\n",
        encoding="utf-8-sig",
    )
    windows = tmp_path / "windows.csv"
    windows.write_text(
        "Quarter,Post Start,Post End\r\nStart,2026-11-08,2026-11-08\r\n"
        "Late | Check,2026-11-08,2026-11-22\r\n",
        encoding="utf-8-sig",
    )
    rounded_down = float(Fraction(1, 3))
    rounded_up = math.nextafter(rounded_down, math.inf)
    report = tmp_path / f"transfer.{extension}"
    assert main([str(panel), "--treated", "Main", "--fit-end", "2026-11-01", "--windows", str(windows),
                 "--rise", "Éast", "--units", "tonnes/week", "--spillover-caps", str(rounded_down), str(rounded_up),
                 "--prediction-errors", "0", "--include-threshold", "--export-scenarios", str(report)]) == 0
    if extension == "csv":
        with report.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        assert [row["Includes zero"] for row in rows] == ["Yes", "Yes", "No", "Yes"]
        assert [float(row["Minimum spillover cap for zero"]) for row in rows] == [0.0, 0.0, rounded_up, rounded_up]
        assert Fraction(rounded_down) < Fraction(1, 3) <= Fraction(rounded_up)
    else:
        text = report.read_text(encoding="utf-8")
        assert "| Includes zero | Minimum spillover cap for zero |" in text
        assert f"| Late \\| Check | {rounded_down} |" in text
        assert f"| No | {rounded_up} |" in text and f"| Yes | {rounded_up} |" in text
        assert "| Yes | 0.0 |" in text


def test_window_threshold_prefers_exact_headers_and_keeps_no_finite_cap(tmp_path: Path) -> None:
    panel = tmp_path / "tonnage.csv"
    panel.write_text("Week,Main,East\n2026-11-01,10,10\n2026-11-08,11,11\n2026-11-15,14,12\n", encoding="utf-8")
    windows = tmp_path / "windows.csv"
    windows.write_text(
        "quarter,post_start,post_end,Post Start\n"
        "Zero,2026-11-08,2026-11-08,2026-11-15\n"
        "Unreachable,2026-11-15,2026-11-15,2026-11-08\n",
        encoding="utf-8",
    )
    report = tmp_path / "transfer.csv"
    assert main([str(panel), "--treated", "Main", "--fit-end", "2026-11-01", "--windows", str(windows),
                 "--rise", "East", "--units", "tonnes/week", "--spillover-caps", "0", "100",
                 "--include-threshold", "--export-scenarios", str(report)]) == 0
    with report.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [(row["Post start"], row["Minimum spillover cap for zero"], row["Includes zero"]) for row in rows] == [
        ("2026-11-08", "0.0", "Yes"), ("2026-11-08", "0.0", "Yes"),
        ("2026-11-15", "No finite cap", "No"), ("2026-11-15", "No finite cap", "No"),
    ]


@pytest.mark.parametrize(("header", "row", "options", "diagnostic"), [
    ("quarter,POST START,Post_Start,post_end", "Window,2026-11-08,2026-11-08,2026-11-08", [],
     "column 'post_start' is ambiguous"),
    ("quarter,post_start,post_end", "Window,2026-11-08,", [], "missing value"),
    ("quarter,post_start,post_end", "Window,2026-11-08,2026-11-08", ["--prediction-errors", "1"],
     "requires zero prediction error"),
])
def test_window_threshold_rejects_bad_window_settings_without_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], header: str, row: str,
    options: list[str], diagnostic: str,
) -> None:
    panel = tmp_path / "tonnage.csv"
    panel.write_text("Week,Main,East\n2026-11-01,10,10\n2026-11-08,11,11\n", encoding="utf-8")
    windows = tmp_path / "windows.csv"
    windows.write_text(f"{header}\n{row}\n", encoding="utf-8")
    report = tmp_path / "transfer.csv"
    series = tmp_path / "fit.csv"
    with pytest.raises(SystemExit) as error:
        main([str(panel), "--treated", "Main", "--fit-end", "2026-11-01", "--windows", str(windows),
              "--units", "tonnes/week", "--spillover-caps", "0", "--include-threshold",
              "--export-scenarios", str(report), "--export-series", str(series), *options])
    assert error.value.code == 2
    assert diagnostic in capsys.readouterr().err
    assert not report.exists()
    assert not series.exists()
