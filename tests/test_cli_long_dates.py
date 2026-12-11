import csv
from pathlib import Path

import pytest

from scfrontier.cli import main


def test_long_panel_validates_calendar_dates_among_milestones(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    panel = tmp_path / "impossible-date.csv"
    panel.write_text(
        "Site,Reading Date,Hourly Count\n"
        "Test,Before opening,100\nControl,Before opening,100\n"
        "Test,2026-02-30,90\nControl,2026-02-30,110\n",
        encoding="utf-8",
    )

    with pytest.raises(SystemExit) as error:
        main([str(panel), "--long", "Site,Reading Date,Hourly Count", "--treated", "Test",
              "--fit-end", "Before opening", "--post", "2026-02-30", "--rise", "Control"])
    assert error.value.code == 2
    diagnostic = capsys.readouterr().err
    assert "line 4, column 2 ('Reading Date'): invalid date '2026-02-30'." in diagnostic
    assert "Use a valid calendar date." in diagnostic


def test_long_panel_rejects_duplicate_date_spellings_among_milestones(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    panel = tmp_path / "two-date-spellings.csv"
    panel.write_text(
        "Site,Reading Date,Hourly Count\n"
        "Test,Before opening,100\nControl,Before opening,100\n"
        "Test,2026-03-05,90\nControl,2026-03-05,110\n"
        "Test,3/5/2026,80\nControl,3/5/2026,120\n",
        encoding="utf-8",
    )

    with pytest.raises(SystemExit) as error:
        main([str(panel), "--long", "Site,Reading Date,Hourly Count", "--treated", "Test",
              "--fit-end", "Before opening", "--post", "2026-03-05", "3/5/2026", "--rise", "Control"])
    assert error.value.code == 2
    diagnostic = capsys.readouterr().err
    assert "line 6, column 2 ('Reading Date'): '3/5/2026' is the same date as '2026-03-05'." in diagnostic
    assert "Use one label for each date." in diagnostic


def test_long_panel_reads_newest_first_bikeshare_iso_weeks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    panel = Path(__file__).resolve().parents[1] / "examples" / "weekly-bikeshare-trips.csv"
    series = tmp_path / "bikeshare-fit.csv"
    args = [str(panel), "--long", "start_station_name,iso_week,completed_trips", "--treated", "Market Loop",
            "--decline", "Canal Steps", "--units", "trips/week"]
    assert main(args + ["--fit-end", "2025-W52", "--post", "2026-W02", "2026-W03",
                        "--export-series", str(series)]) == 0
    report = capsys.readouterr().out
    assert "Allowing spillover of up to 60.000 trips/week per donor" in report
    assert "Fit periods: 2025-W49 to 2025-W52 (4)" in report
    assert "Gap at one best fit (treated minus synthetic): +30.000" in report
    with series.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    assert [(row["period"], row["phase"], float(row["gap"])) for row in rows] == [
        ("2025-W49", "fit", 0.0), ("2025-W50", "fit", 0.0), ("2025-W51", "fit", 0.0),
        ("2025-W52", "fit", 0.0), ("2026-W01", "unused", 25.0),
        ("2026-W02", "post", 24.0), ("2026-W03", "post", 36.0),
    ]

    with pytest.raises(SystemExit) as error:
        main(args + ["--fit-end", "2026-W02", "--post", "2025-W52"])
    assert error.value.code == 2
    assert "post periods must come after --fit-end" in capsys.readouterr().err


def test_long_panel_reports_invalid_iso_week_in_the_exact_period_column(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    panel = tmp_path / "invalid-week.csv"
    panel.write_text(
        "station,ISO Week,iso_week,trips\n"
        "Market Loop,2025-W52,2025-W52,780\nCanal Steps,2025-W52,2025-W52,900\n"
        "Market Loop,2026-W01,2025-W53,860\nCanal Steps,2026-W01,2025-W53,910\n",
        encoding="utf-8",
    )
    with pytest.raises(SystemExit) as error:
        main([str(panel), "--long", "station,iso_week,trips", "--treated", "Market Loop",
              "--fit-end", "2025-W52", "--post", "2025-W53", "--decline", "Canal Steps"])
    assert error.value.code == 2
    assert "line 4, column 3 ('iso_week'): invalid ISO week '2025-W53'" in capsys.readouterr().err
