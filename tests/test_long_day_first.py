import csv
from pathlib import Path

import pytest

from scfrontier.cli import main


RESPONSE_TIMES = Path(__file__).resolve().parents[1] / "examples" / "weekly-response-times.csv"


def test_long_day_first_reads_weekly_dispatch_export(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    series = tmp_path / "response-fit.csv"
    assert main([str(RESPONSE_TIMES), "--long", "Dispatch Zone,Week Ending,Mean Response (min)",
                 "--long-day-first", "--treated", "Central Dispatch", "--fit-end", "2026-11-08",
                 "--post", "2026-11-22", "2026-11-29", "--rise", "East Dispatch",
                 "--units", "minutes", "--export-series", str(series)]) == 0
    report = capsys.readouterr().out
    assert "Long CSV periods: day-first dates converted to YYYY-MM-DD." in report
    assert "Allowing spillover of up to 6.000 minutes per donor" in report
    with series.open(encoding="utf-8-sig", newline="") as handle:
        assert [(row["period"], row["gap"]) for row in csv.DictReader(handle) if row["phase"] == "post"] == [
            ("2026-11-22", "-2.75"), ("2026-11-29", "-3.25"),
        ]


def test_day_first_uses_exact_header_and_merges_padded_dates(tmp_path: Path) -> None:
    panel = tmp_path / "dispatch.csv"
    panel.write_text(
        "Zone,week_ending,Week Ending,Minutes\r\n"
        "Cœur,2026-01-01,01/02/2026,21\r\n"
        "Côte,2026-01-01,1/2/2026,23\r\n"
        "Cœur,2026-02-01,04/01/2026,20\r\n"
        "Côte,2026-02-01,4/1/2026,20\r\n",
        encoding="utf-8-sig",
    )
    series = tmp_path / "dispatch-fit.csv"
    assert main([str(panel), "--long", "Zone,Week Ending,Minutes", "--long-day-first", "--treated", "Cœur",
                 "--fit-end", "2026-01-04", "--post", "2026-02-01", "--export-series", str(series)]) == 0
    with series.open(encoding="utf-8-sig", newline="") as handle:
        assert [(row["period"], row["gap"]) for row in csv.DictReader(handle)] == [
            ("2026-01-04", "0.0"), ("2026-02-01", "-2.0"),
        ]


@pytest.mark.parametrize(("extra", "diagnostic"), [
    ("T,2028-03-01,21", "--long-day-first expects a date in DD/MM/YYYY format"),
    ("T,29/02/2027,21", "invalid day-first date '29/02/2027'"),
    ("T,,21", "missing label"),
    ("T,1/2/2028,21", "duplicate observation for unit 'T', period '2028-02-01' (first seen on line 2)"),
])
def test_day_first_rejects_invalid_or_duplicate_observations(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], extra: str, diagnostic: str,
) -> None:
    panel = tmp_path / "dispatch.csv"
    panel.write_text(f"Zone,Date,Minutes\nT,01/02/2028,20\nD,01/02/2028,20\n{extra}\n", encoding="utf-8")
    series = tmp_path / "dispatch-fit.csv"
    with pytest.raises(SystemExit) as error:
        main([str(panel), "--long", "Zone,Date,Minutes", "--long-day-first", "--treated", "T",
              "--fit-end", "2028-02-01", "--post", "2028-02-29", "--export-series", str(series)])
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "line 4, column" in message
    assert diagnostic in message
    assert not series.exists()


@pytest.mark.parametrize("kind", ["post", "holdout"])
def test_day_first_window_file_rejects_ambiguous_slash_dates(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str,
) -> None:
    panel = tmp_path / "dispatch.csv"
    panel.write_text(
        "Zone,Date,Minutes\nT,01/01/2026,20\nD,01/01/2026,20\nT,02/01/2026,21\nD,02/01/2026,22\n"
        "T,01/02/2026,23\nD,01/02/2026,27\n",
        encoding="utf-8",
    )
    windows = tmp_path / "windows.csv"
    report = tmp_path / "windows-report.csv"
    if kind == "post":
        header = "quarter,post_start,post_end"
        args = ["--fit-end", "2026-01-01", "--windows", str(windows),
                "--spillover-caps", "0", "--export-scenarios", str(report)]
    else:
        header = "window,holdout_start,holdout_end"
        args = ["--fit-end", "2026-02-01", "--holdout-windows", str(windows), "--export-holdouts", str(report)]
    command = [str(panel), "--long", "Zone,Date,Minutes", "--long-day-first", "--treated", "T", "--units",
               "minutes", *args]
    windows.write_text(f"{header}\nReview,01/02/2026,01/02/2026\n", encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main(command)
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "windows.csv: line 2, column 2" in message
    assert "use a YYYY-MM-DD period" in message
    assert not report.exists()

    windows.write_text(f"{header}\nReview,2026-02-01,2026-02-01\n", encoding="utf-8")
    assert main(command) == 0
    with report.open(encoding="utf-8-sig", newline="") as handle:
        row = next(csv.DictReader(handle))
    first = "Post start" if kind == "post" else "Holdout start"
    gap = "Lowest gap" if kind == "post" else "Mean gap"
    assert (row[first], row[gap]) == ("2026-02-01", "-4.0")
