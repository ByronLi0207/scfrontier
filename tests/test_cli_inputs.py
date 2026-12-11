import csv
import re
import subprocess
import sys
from pathlib import Path

import pytest

from scfrontier.cli import main


RIDERSHIP = Path(__file__).resolve().parents[1] / "examples" / "monthly-ridership.csv"


def test_custom_outcome_units_label_report(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(RIDERSHIP), "--treated", "Harbor", "--fit-end", "2025-04",
                 "--post", "2025-05", "2025-06", "--fit-cap", "9", "--units", "rides"]) == 0
    lines = capsys.readouterr().out.splitlines()
    # The threshold sits on a rounding boundary, so its last digit depends on the solver build.
    assert re.fullmatch(
        r"Allowing spillover of up to 5\.65[01] rides per donor makes a zero gap possible\.", lines[0]
    )
    assert "Values are in rides." in lines


def test_infeasible_donor_pool_returns_nonzero_exit_status() -> None:
    report = subprocess.run(
        [sys.executable, "-m", "scfrontier.cli", str(RIDERSHIP), "--treated", "Harbor", "--fit-end", "2025-04",
         "--post", "2025-05", "2025-06", "--fit-cap", "9", "--exclude", "Harbor East"],
        capture_output=True, encoding="utf-8",
    )
    assert report.returncode == 1
    assert "No nonnegative donor weights" in report.stdout
    assert "Increase --fit-cap" in report.stdout


def test_metadata_error_explains_donor_filters(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    panel = tmp_path / "metadata.csv"
    panel.write_text(
        "period,T,D,region\n2023-11-01,100,100,Central\n2023-12-01,105,104,Central\n",
        encoding="utf-8-sig",
    )
    args = [str(panel), "--treated", "T", "--fit-end", "2023-11-01", "--post", "2023-12-01"]
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 2
    diagnostic = capsys.readouterr().err.split("scfrontier: error: ", 1)[1]
    assert f"{panel.name}: line 2, column 4 ('region')" in diagnostic
    assert "--exclude" in diagnostic and "--donors" in diagnostic
    assert main(args + ["--exclude", "region"]) == 0
    assert main(args + ["--donors", "D"]) == 0


def test_panel_encoding_error_explains_how_to_save_csv(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    panel = tmp_path / "generation.csv"
    panel.write_bytes(b"year,Qu\xe9bec,Ontario\n2012,100,100\n2015,110,100\n")
    with pytest.raises(SystemExit) as error:
        main([str(panel), "--treated", "Québec", "--fit-end", "2012", "--post", "2015"])
    assert error.value.code == 2
    diagnostic = capsys.readouterr().err.split("scfrontier: error: ", 1)[1]
    assert f"{panel}: Could not read the panel as UTF-8." in diagnostic
    assert "Save the panel as a UTF-8 CSV with one row per period and one numeric column per unit." in diagnostic


def test_excel_panel_ignores_empty_unnamed_trailing_columns(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    panel = tmp_path / "counts.csv"
    panel.write_text(
        'Month Ending,Central Cut,Harbor Link,Notes,,\r\n'
        '2026-09-30,"1,050","1,050",Final,,\r\n'
        '2026-11-30,990,"1,040",Final,\r\n',
        encoding="utf-8-sig",
    )
    assert main([str(panel), "--treated", "Central Cut", "--donors", "Harbor Link",
                 "--fit-end", "2026-09-30", "--post", "2026-11-30", "--rise", "Harbor Link"]) == 0
    assert "Allowing spillover of up to 50.000 outcome units per donor" in capsys.readouterr().out


def test_excel_panel_reports_values_under_an_unnamed_trailing_column(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    panel = tmp_path / "counts.csv"
    panel.write_text("Month Ending,T,D,,\n2026-09-30,100,100,,\n2026-11-30,90,110,,25\n", encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main([str(panel), "--treated", "T", "--fit-end", "2026-09-30", "--post", "2026-11-30"])
    assert error.value.code == 2
    diagnostic = capsys.readouterr().err
    assert "line 3, column 5: data under an unnamed column" in diagnostic
    assert "Give column 5 a name on line 1 or remove it from the CSV." in diagnostic


@pytest.mark.parametrize("missing_row", ["2026-10-31,,", "2026-10-31,100"], ids=["blank", "short-row"])
def test_missing_panel_values_explain_how_to_omit_an_unused_period(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], missing_row: str,
) -> None:
    panel = tmp_path / "counts.csv"
    panel.write_text(f"Month Ending,T,D\n2026-09-30,100,100\n{missing_row}\n2026-11-30,90,110\n", encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main([str(panel), "--treated", "T", "--fit-end", "2026-09-30", "--post", "2026-11-30"])
    assert error.value.code == 2
    diagnostic = capsys.readouterr().err
    assert "line 3, column" in diagnostic
    assert "the missing observation." in diagnostic
    assert "If this period is unused, remove its entire row from the analysis CSV." in diagnostic


def test_scenario_export_explains_how_to_convert_day_first_dates(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    panel = tmp_path / "counts.csv"
    report = tmp_path / "scenarios.csv"
    panel.write_text("Month Ending,T,D\n30/9/2026,100,100\n30/11/2026,90,110\n", encoding="utf-8")
    args = [str(panel), "--treated", "T", "--units", "vehicles per weekday",
            "--spillover-caps", "0", "20", "--export-scenarios", str(report)]
    with pytest.raises(SystemExit) as error:
        main(args + ["--fit-end", "30/9/2026", "--post", "30/11/2026"])
    assert error.value.code == 2
    diagnostic = capsys.readouterr().err
    assert "line 2, column 1 ('Month Ending'): invalid date '30/9/2026'" in diagnostic
    assert "Convert day-first dates to YYYY-MM-DD before saving the CSV." in diagnostic
    assert not report.exists()

    panel.write_text("Month Ending,T,D\n2026-09-30,100,100\n2026-11-30,90,110\n", encoding="utf-8")
    assert main(args + ["--fit-end", "2026-09-30", "--post", "2026-11-30"]) == 0
    assert "Zero is possible at 1 of 2 spillover caps." in capsys.readouterr().out


def test_fit_end_error_shows_matching_full_period_label(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    panel = tmp_path / "dates.csv"
    panel.write_text(
        "period,T,D\n2023-11-01,100,100\n2023-12-01,105,104\n2024-01-01,110,105\n",
        encoding="utf-8",
    )
    args = [str(panel), "--treated", "T", "--post", "2024-01-01", "--fit-end"]
    with pytest.raises(SystemExit) as error:
        main(args + ["2023-12"])
    assert error.value.code == 2
    diagnostic = capsys.readouterr().err.split("scfrontier: error: ", 1)[1]
    assert f"{panel.name}: column 1" in diagnostic
    assert "--fit-end" in diagnostic and "'2023-12'" in diagnostic
    assert "Use an exact period label" in diagnostic and "'2023-12-01'" in diagnostic
    assert main(args + ["2023-12-01"]) == 0


def test_long_source_error_explains_panel_layout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    source = tmp_path / "tobacco-source.csv"
    source.write_text(
        '"year","locationabbr","locationdesc","data_value","data_value_unit"\n'
        '"1970","AK","Alaska","121.3",\n'
        '"1970","AL","Alabama","89.8",\n',
        encoding="utf-8",
    )
    with pytest.raises(SystemExit) as error:
        main([str(source), "--treated", "California", "--fit-end", "1988", "--post", "1990", "1991"])
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "line 2, column 2 ('locationabbr')" in message
    assert "one row per period and one numeric column per unit" in message
    assert "reshape a long table" in message


def test_long_panel_resolves_headers_and_exports_quoted_traffic_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    source = tmp_path / "traffic.csv"
    series = tmp_path / "series.csv"
    source.write_text(
        'Month,site_name,Avg Daily Trips,avg_daily_trips,Notes\n'
        '2026-01,Other,unused,"1,050",Final\n'
        '2025-12,Pattullo,unused,"1,000",Final\n'
        '2026-01,Pattullo,unused,"1,100",Final\n'
        '2025-12,Other,unused,"1,000",Final\n',
        encoding="utf-8-sig",
    )
    assert main([str(source), "--long", "Site Name,month,avg_daily_trips",
                 "--treated", "Other", "--fit-end", "2025-12", "--post", "2026-01",
                 "--rise", "Pattullo", "--units", "trips/day", "--export-series", str(series)]) == 0
    output = capsys.readouterr().out
    assert "Read long CSV using 'site_name' for units, 'Month' for periods, and 'avg_daily_trips' for values." in output
    assert "Allowing spillover of up to 50.000 trips/day per donor" in output
    with series.open(encoding="utf-8-sig", newline="") as handle:
        assert [(row["period"], row["phase"], float(row["gap"])) for row in csv.DictReader(handle)] == [
            ("2025-12", "fit", 0.0), ("2026-01", "post", -50.0),
        ]


@pytest.mark.parametrize(("option", "expected_donors"), [
    ("--exclude", "Pine Junction"),
    ("--donors", "Harbor East, Hillcrest"),
])
def test_repeated_donor_filters_keep_each_list(
    capsys: pytest.CaptureFixture[str], option: str, expected_donors: str,
) -> None:
    args = [str(RIDERSHIP), "--treated", "Harbor", "--fit-end", "2025-04",
            "--post", "2025-05", "2025-06", "--fit-cap", "65"]
    assert main(args + [option, "Harbor East", option, "Hillcrest"]) == 0
    repeated = capsys.readouterr().out
    assert f"Donors: {expected_donors}" in repeated.splitlines()
    assert main(args + [option, "Harbor East,Hillcrest"]) == 0
    assert capsys.readouterr().out == repeated


@pytest.mark.parametrize(("original", "option", "first", "last"), [
    (["--fit-end", "2025-04"], "--treated", "Hillcrest", "Harbor"),
    (["--treated", "Harbor"], "--fit-end", "2025-03", "2025-04"),
    (["--treated", "Harbor", "--fit-end", "2025-04"], "--log-index", "2025-02", "2025-01"),
    (["--treated", "Harbor", "--fit-end", "2025-04"], "--slack", "1", "0"),
    (["--treated", "Harbor", "--fit-end", "2025-04"], "--fit-cap", "30", "15"),
    (["--treated", "Harbor", "--fit-end", "2025-04"], "--export-series", "first.csv", "last.csv"),
])
def test_single_value_options_reject_repeated_settings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], original: list[str],
    option: str, first: str, last: str,
) -> None:
    if option == "--export-series":
        first, last = str(tmp_path / first), str(tmp_path / last)
    args = [str(RIDERSHIP), *original, "--post", "2025-05", "2025-06"]
    with pytest.raises(SystemExit) as error:
        main(args + [option, first, f"{option}={last}"])
    assert error.value.code == 2
    assert f"argument {option}: specify this option only once" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("cell", ["0,125", "00,125", "-0,125"])
def test_leading_zero_comma_group_reports_decimal_point(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], cell: str,
) -> None:
    path = tmp_path / "comma.csv"
    path.write_text(f'month,Harbor,East\n2025-01,0.1,0.1\n2025-02,"{cell}",0.100\n', encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main([str(path), "--treated", "Harbor", "--fit-end", "2025-01",
              "--post", "2025-02", "--decline", "East"])
    assert error.value.code == 2
    capture = capsys.readouterr()
    assert f"{path}: line 3, column 2 ('Harbor')" in capture.err
    assert repr(cell) in capture.err and "Use a decimal point" in capture.err
    assert capture.out == ""


@pytest.mark.parametrize("suffix", ["", "-15"], ids=["months", "dates"])
def test_iso_periods_reject_rows_out_of_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], suffix: str,
) -> None:
    path = tmp_path / "order.csv"
    path.write_text(
        f"period,T,A,B\n2025-01{suffix},100,100,100\n2025-03{suffix},150,150,200\n"
        f"2025-02{suffix},120,120,120\n2025-04{suffix},140,120,160\n", encoding="utf-8",
    )
    with pytest.raises(SystemExit) as error:
        main([str(path), "--treated", "T", "--fit-end", f"2025-02{suffix}",
              "--post", f"2025-04{suffix}", "--decline", "A"])
    assert error.value.code == 2
    capture = capsys.readouterr()
    assert f"{path}: line 4, column 1 ('period')" in capture.err
    assert f"'2025-02{suffix}' comes before '2025-03{suffix}'" in capture.err
    assert "Sort the rows" in capture.err
    assert capture.out == ""


def test_custom_period_labels_keep_file_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "custom.csv"
    path.write_text("period,T,A\nphase-9,100,100\nphase-2,120,120\nphase-1,140,130\n", encoding="utf-8")
    assert main([str(path), "--treated", "T", "--fit-end", "phase-2", "--post", "phase-1"]) == 0
    output = capsys.readouterr().out
    assert "Fit periods: phase-9 to phase-2 (2)" in output
    assert "Allowing spillover of up to 10.000 outcome units per donor" in output
