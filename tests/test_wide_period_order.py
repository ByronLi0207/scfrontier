import csv
from pathlib import Path

import pytest

from scfrontier.cli import main


WATER_DEMAND = Path(__file__).resolve().parents[1] / "examples" / "weekly-zone-demand.csv"


def test_sort_periods_reads_newest_first_water_dashboard(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    series = tmp_path / "water-fit.csv"
    assert main([str(WATER_DEMAND), "--sort-periods", "--treated", "Cedar Zone",
                 "--fit-end", "2026-11-08", "--post", "2026-11-22", "2026-11-29",
                 "--rise", "Canal Zone", "--units", "m3/week", "--export-series", str(series)]) == 0
    report = capsys.readouterr().out
    assert "Allowing spillover of up to 180.000 m3/week per donor" in report
    with series.open(encoding="utf-8-sig", newline="") as handle:
        assert [(row["period"], row["phase"], row["gap"]) for row in csv.DictReader(handle)] == [
            ("2026-10-18", "fit", "0.0"), ("2026-10-25", "fit", "0.0"),
            ("2026-11-01", "fit", "0.0"), ("2026-11-08", "fit", "0.0"),
            ("2026-11-15", "unused", "-20.0"),
            ("2026-11-22", "post", "-90.0"), ("2026-11-29", "post", "-90.0"),
        ]


def test_sort_periods_keeps_monthly_values_with_original_labels(tmp_path: Path) -> None:
    panel = tmp_path / "meters.csv"
    panel.write_text(
        'Month,Prüfzone,Écart\r\n2026-11,"1,001.25","1,002.50"\r\n'
        '2026-09,"1,000.00","1,000.00"\r\n2026-10,"1,005.00","1,005.00"\r\n',
        encoding="utf-8-sig",
    )
    series = tmp_path / "meters-fit.csv"
    assert main([str(panel), "--sort-periods", "--treated", "Prüfzone",
                 "--fit-end", "2026-10", "--post", "2026-11", "--export-series", str(series)]) == 0
    with series.open(encoding="utf-8-sig", newline="") as handle:
        assert [(row["period"], row["gap"]) for row in csv.DictReader(handle)] == [
            ("2026-09", "0.0"), ("2026-10", "0.0"), ("2026-11", "-1.25"),
        ]


@pytest.mark.parametrize(("rows", "diagnostic"), [
    ("2026-11-22,1,0\r\n2026-11-01,1,1\r\n", "line 2, column 3 ('D'): use a positive value"),
    ("2026-11-22,1,1\r\n2026-11-02,1,\r\n", "line 3, column 3 ('D'): empty cell"),
    ('2026-11-22,1,"1,25"\r\n2026-11-02,1,1\r\n', "line 2, column 3 ('D'): invalid thousands grouping"),
    ("2026-11-22,1,1\r\n2026-11,1,1\r\n", "line 3, column 1 ('Date'): --sort-periods requires"),
    ("2026-11-31,1,1\r\n2026-11-01,1,1\r\n", "line 2, column 1 ('Date'): invalid date"),
    ("2026-11-01,1,1\r\n", "period '2026-11-22' is not in the panel"),
])
def test_sort_periods_reports_errors_without_an_export(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], rows: str, diagnostic: str,
) -> None:
    panel = tmp_path / "meters.csv"
    panel.write_text("Date,T,D\r\n" + rows, encoding="utf-8-sig")
    series = tmp_path / "meters-fit.csv"
    with pytest.raises(SystemExit) as error:
        main([str(panel), "--sort-periods", "--treated", "T", "--fit-end", "2026-11-01",
              "--post", "2026-11-22", "--log-index", "2026-11-01", "--export-series", str(series)])
    assert error.value.code == 2
    assert diagnostic in capsys.readouterr().err
    assert not series.exists()
