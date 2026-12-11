import csv
from codecs import BOM_UTF8
from pathlib import Path

import pytest

from scfrontier.cli import main


HEADER = [
    "Treated unit", "Fit start", "Fit end", "Post periods", "Units", "Fit error cap",
    "Scale", "Donors", "Donors allowed to rise", "Spillover cap per donor", "Lowest gap",
    "Highest gap", "Includes zero",
]


@pytest.fixture
def panel(tmp_path: Path) -> Path:
    path = tmp_path / "bridge-panel.csv"
    path.write_text(
        '  Month , North Bridge , Éast  Free , WestFree , Unused\n'
        '12/1/2024,"1,250","1,200","1,300",closed\n\n'
        '1/1/2025,"1,325","1,400","1,350",closed\n'
        '2025/02/01,"1,325","1,500","1,350",closed\n',
        encoding="utf-8-sig",
    )
    return path


def bridge_args(panel: Path) -> list[str]:
    return [
        str(panel), "--treated", "north bridge", "--fit-end", "12/1/2024",
        "--post", "1/1/2025", "2025/02/01", "--fit-cap", "25",
        "--exclude", "Unused", "--rise", "éast free", "--units", "trucks per weekday",
    ]


def test_csv_exports_sharp_ranges_and_original_keys(
    panel: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    output = tmp_path / "scenarios.csv"
    args = bridge_args(panel)
    assert main(args + ["--spillover-caps", "0", "100", "150", "--export-scenarios", str(output)]) == 0
    summary, location = capsys.readouterr().out.splitlines()
    assert summary == "Zero is possible at 1 of 3 spillover caps."
    assert location.startswith("Wrote scenarios to ")
    assert Path(location.removeprefix("Wrote scenarios to ")) == output
    assert output.read_bytes().startswith(BOM_UTF8)
    with output.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == HEADER
        rows = list(reader)
    for row in rows:
        assert [row[key] for key in HEADER[:9]] == [
            "North Bridge", "12/1/2024", "12/1/2024", "1/1/2025, 2025/02/01",
            "trucks per weekday", "25.0", "original", "Éast  Free, WestFree", "Éast  Free",
        ]
    assert [float(row["Spillover cap per donor"]) for row in rows] == [0, 100, 150]
    # East's weight w is between 1/4 and 3/4: |1250-(1300-100*w)| <= 25.
    # The mean unadjusted gap is -25-100*w. An East-only rise adds at most cap*w.
    # Thus the minimum is always -100, and the maximum is -50, -25, then 12.5.
    assert [float(row["Lowest gap"]) for row in rows] == pytest.approx([-100, -100, -100])
    assert [float(row["Highest gap"]) for row in rows] == pytest.approx([-50, -25, 12.5])
    assert [row["Includes zero"] for row in rows] == ["No", "No", "Yes"]


def test_markdown_uses_log_units_and_includes_zero_at_an_endpoint(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    panel = tmp_path / "log.csv"
    panel.write_text("Date,North|Bridge,Free_One\n2025-01-01,100,100\n2025-02-01,110,110\n",
                     encoding="utf-8")
    output = tmp_path / "scenarios.md"
    assert main([
        str(panel), "--treated", "North|Bridge", "--fit-end", "2025-01-01",
        "--post", "2025-02-01", "--log-index", "2025-01-01", "--slack", "0.1",
        "--spillover-caps", "0", "0.001", "1", "--export-scenarios", str(output),
    ]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "Zero is possible at 3 of 3 spillover caps."
    report = output.read_text(encoding="utf-8")
    assert r"North\|Bridge" in report and r"Free\_One" in report
    assert "**Units** log points" in report and "**Scale**" not in report
    assert "**Index base period** 2025-01-01" in report and "**Fit slack** 0.1" in report
    assert "**Donors allowed to rise** Free\\_One" in report
    assert "**Donors allowed to decline** Free\\_One" in report
    assert "| Spillover cap per donor | Lowest gap | Highest gap | Includes zero |" in report
    assert "| 0.0 | 0.0 | 0.0 | Yes |" in report
    assert "| 0.001 | -0.001 | 0.001 | Yes |" in report
    assert "| 1.0 | -1.0 | 1.0 | Yes |" in report


def test_markdown_explains_the_gap_and_fit_cap(tmp_path: Path) -> None:
    panel = Path(__file__).resolve().parents[1] / "examples" / "toll-monthly.csv"
    output = tmp_path / "scenarios.md"
    assert main([
        str(panel), "--treated", "NB01", "--fit-end", "2025-12", "--post", "2026-01", "2026-02", "2026-03",
        "--fit-cap", "60", "--rise", "EB02", "WB03", "--units", "trucks per weekday",
        "--spillover-caps", "0", "--export-scenarios", str(output),
    ]) == 0
    report = output.read_text(encoding="utf-8")
    assert "**Input file** toll-monthly.csv" in report
    assert "**Largest absolute pre-period error** 25.1 at the best fit, 60.0 allowed" in report
    assert "observed minus the spillover-adjusted synthetic outcome" in report
    assert "predicts the untreated outcome without error" in report
    assert "**Scale**" not in report


@pytest.mark.parametrize("suffix", ["md", "csv"])
def test_exports_series_and_scenarios_for_the_same_panel(
    panel: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], suffix: str,
) -> None:
    scenarios = tmp_path / f"scenarios.{suffix}"
    series = tmp_path / "fitted.csv"
    assert main(bridge_args(panel) + ["--spillover-caps", "0", "150",
                                    "--export-scenarios", str(scenarios),
                                    "--export-series", str(series)]) == 0
    summary, scenario_location, series_location = capsys.readouterr().out.splitlines()
    assert summary == "Zero is possible at 1 of 2 spillover caps."
    assert Path(scenario_location.removeprefix("Wrote scenarios to ")) == scenarios
    assert Path(series_location.removeprefix("Wrote series for one best fit to ")) == series

    with series.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == ["period", "phase", "treated", "synthetic", "gap", "treated_unit", "units"]
        rows = list(reader)
    assert series.read_bytes().startswith(BOM_UTF8)
    assert {row["treated_unit"] for row in rows} == {"North Bridge"}
    assert {row["units"] for row in rows} == {"trucks per weekday"}
    assert [(row["period"], row["phase"]) for row in rows] == [
        ("12/1/2024", "fit"), ("1/1/2025", "post"), ("2025/02/01", "post"),
    ]
    # The best fit assigns half to each donor, exactly matching 1,250 before
    # the toll. The two post-period donor averages are 1,375 and 1,425.
    assert [float(row["gap"]) for row in rows] == pytest.approx([0, -50, -100])
    # With 25 fit error allowed, East's weight can be 3/4. A 150 rise
    # gives the highest gap: -25 - 100*(3/4) + 150*(3/4) = 12.5.
    if suffix == "md":
        report = scenarios.read_text(encoding="utf-8")
        assert "**Fitted series file** fitted.csv" in report
        assert "**scfrontier version** " in report
        assert "| 150.0 | -100.0 | 12.5 | Yes |" in report
    else:
        with scenarios.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            assert reader.fieldnames == HEADER
            zero, shifted = list(reader)
        assert zero["Includes zero"] == "No"
        assert shifted["Includes zero"] == "Yes"
        assert float(shifted["Highest gap"]) == pytest.approx(12.5)


@pytest.mark.parametrize(("options", "message"), [
    (["--spillover-caps", "0"], "use --spillover-caps and --export-scenarios together"),
    (["--export-scenarios", "scenarios.csv"], "use --spillover-caps and --export-scenarios together"),
    (["--spillover-caps", "-1", "--export-scenarios", "scenarios.csv"], "zero or positive and finite"),
    (["--spillover-caps", "nan", "--export-scenarios", "scenarios.csv"], "zero or positive and finite"),
    (["--spillover-caps", "0", "--export-scenarios", "scenarios.xlsx"], "use a .csv or .md path"),
])
def test_invalid_scenario_options_write_no_file(
    panel: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch, options: list[str], message: str,
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as error:
        main(bridge_args(panel) + options)
    assert error.value.code == 2
    assert message in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == [panel]


def test_export_requires_units_on_the_original_scale(
    panel: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    output = tmp_path / "scenarios.csv"
    with pytest.raises(SystemExit) as error:
        main(bridge_args(panel)[:-2] + ["--spillover-caps", "0", "--export-scenarios", str(output)])
    assert error.value.code == 2
    assert "set --units" in capsys.readouterr().err
    assert not output.exists()


@pytest.mark.parametrize(("last_date", "message"), [
    ("2024/11/30", "Sort the rows"),
    ("2/30/2025", "Use a valid calendar date"),
    ("2025-01-01", "same date"),
])
def test_scenario_date_errors_point_to_the_input_field(
    panel: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str],
    last_date: str, message: str,
) -> None:
    panel.write_text(panel.read_text(encoding="utf-8-sig").replace("2025/02/01", last_date), encoding="utf-8")
    output = tmp_path / "scenarios.csv"
    with pytest.raises(SystemExit) as error:
        main(bridge_args(panel) + ["--spillover-caps", "0", "--export-scenarios", str(output)])
    assert error.value.code == 2
    error_text = capsys.readouterr().err
    assert f"{panel}: line 5, column 1 ('Month')" in error_text
    assert message in error_text
    assert not output.exists()


@pytest.mark.parametrize(("existing", "series", "scenarios", "message"), [
    ("series.csv", "series.csv", None, "File exists"),
    ("scenarios.csv", None, "scenarios.csv", "Choose a new output path"),
    ("series.csv", "series.csv", "scenarios.md", "File exists"),
    ("scenarios.md", "series.csv", "scenarios.md", "Choose a new output path"),
])
def test_exports_keep_existing_files_without_leaving_partial_reports(
    panel: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str],
    existing: str, series: str | None, scenarios: str | None, message: str,
) -> None:
    saved = tmp_path / existing
    saved.write_text("previous report", encoding="utf-8")
    args = bridge_args(panel)
    if scenarios is not None:
        args += ["--spillover-caps", "0", "--export-scenarios", str(tmp_path / scenarios)]
    if series is not None:
        args += ["--export-series", str(tmp_path / series)]
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 2
    capture = capsys.readouterr()
    assert capture.out == ""
    assert str(saved) in capture.err and message in capture.err
    assert saved.read_text(encoding="utf-8") == "previous report"
    assert set(tmp_path.iterdir()) == {panel, saved}


def test_paired_export_requires_two_output_paths(
    panel: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    output = tmp_path / "shared.csv"
    with pytest.raises(SystemExit) as error:
        main(bridge_args(panel) + ["--spillover-caps", "0", "--export-scenarios", str(output),
                                  "--export-series", str(output)])
    assert error.value.code == 2
    assert "choose different paths" in capsys.readouterr().err
    assert not output.exists()


@pytest.mark.parametrize("paired", [False, True])
def test_infeasible_fit_reports_the_fix_without_writing_a_table(
    panel: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], paired: bool,
) -> None:
    output = tmp_path / "scenarios.csv"
    series = tmp_path / "series.csv"
    args = bridge_args(panel)
    args[args.index("25")] = "1"
    args += ["--donors", "WestFree", "--spillover-caps", "0", "150", "--export-scenarios", str(output)]
    if paired:
        args += ["--export-series", str(series)]
    assert main(args) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "Increase --fit-cap by 49.0 to 50.0 (trucks per weekday)" in lines[2]
    assert lines[-1] == "No scenario table was written."
    assert ("No fitted series was written." in lines) == paired
    assert not output.exists() and not series.exists()
