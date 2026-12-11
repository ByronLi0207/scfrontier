import csv
from fractions import Fraction
from pathlib import Path

import pytest

from scfrontier.cli import main


@pytest.fixture
def panel(tmp_path: Path) -> Path:
    path = tmp_path / "screenline-counts.csv"
    path.write_text(
        ' Date , NB01 , ÉB02 , WB03 \n'
        '2025-01-01,"1,250","1,200","1,300"\n'
        '\n'
        ' , , , \n'
        '2/1/2025,1305,1225,1325\n'
        '2025/03/01,1322,1240,1340\n'
        '2025-04-01,1470,1575,1475\n'
        '2025-05-01,1485,1595,1495\n'
        '6/1/2025,1420,1535,1435\n'
        '2025-07-01,1315,1445,1345\n',
        encoding="utf-8-sig",
    )
    return path


def fit_args(panel: Path) -> list[str]:
    return [str(panel), "--treated", "nb01", "--fit-end", "2025/03/01", "--fit-cap", "25",
            "--rise", "éb02", "--units", "trucks per weekday"]


def scenario_args(output: Path) -> list[str]:
    return ["--spillover-caps", "50", "--export-scenarios", str(output)]


def read_scenarios(output: Path) -> list[dict[str, str]]:
    with output.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def test_holdout_bias_and_prediction_error_use_separate_fits(
    panel: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    output = tmp_path / "prediction.csv"
    assert main(fit_args(panel) + [
        "--post", "2025-04-01", "2025-05-01", "6/1/2025",
        "--holdout", "2025-02-01", "3/1/2025", "--prediction-errors", "0", "22.5", "25",
    ] + scenario_args(output)) == 0

    rows = read_scenarios(output)
    assert [float(row["Prediction error"]) for row in rows] == [0, 22.5, 25]
    assert {row["Treated unit"] for row in rows} == {"NB01"}
    assert {row["Units"] for row in rows} == {"trucks per weekday"}
    assert all(any(row[column] for row in rows) for column in rows[0])
    # January is matched at East weight 1/2. The two subsequent observed-minus-
    # predicted gaps are +30 and +32. Fitting through March would give +15.
    assert [float(row["Holdout mean gap"]) for row in rows] == pytest.approx([31] * 3)
    # Through March, the three gap constraints are |100*w - c| <= 25
    # for c = 50, 20, and 18. Hence w is in [0.25, 0.43]. For April
    # through June the mean gap is -10-100*w, and added spillover is in
    # [0, 50*w]. The unexpanded interval is [-53, -22.5].
    assert [float(row["Lowest gap"]) for row in rows] == pytest.approx([-53, -75.5, -78])
    assert [float(row["Highest gap"]) for row in rows] == pytest.approx([-22.5, 0, 2.5])
    assert [row["Includes zero"] for row in rows] == ["No", "Yes", "Yes"]
    report = capsys.readouterr().out.splitlines()
    assert report[0].startswith("Zero is possible")
    location = "Wrote scenarios to "
    assert report[-1].startswith(location)
    assert Path(report[-1].removeprefix(location)) == output


@pytest.mark.parametrize(("suffix", "budget"), [("csv", None), ("csv", "25"), ("md", "25")])
def test_quarter_windows_use_inclusive_panel_labels_and_keep_keys(
    panel: Path, tmp_path: Path, suffix: str, budget: str | None,
) -> None:
    windows = tmp_path / "quarters.csv"
    windows.write_text(
        "  POST_END , QuArTeR , post_start \n"
        "07/01/2025,Q3 | review,2025/07/01\n"
        "\n"
        ",,\n"
        "2025-06-01,2025 Q2,4/1/2025\n",
        encoding="utf-8-sig",
    )
    output = tmp_path / f"quarter-report.{suffix}"
    args = fit_args(panel) + ["--windows", str(windows)] + scenario_args(output)
    series = tmp_path / "quarter-fit.csv"
    if suffix == "md":
        args += ["--export-series", str(series)]
    if budget is not None:
        args += ["--prediction-errors", budget]
    assert main(args) == 0
    if suffix == "csv":
        rows = read_scenarios(output)
        assert [row["Window"] for row in rows] == ["Q3 | review", "2025 Q2"]
        assert [row["Post start"] for row in rows] == ["2025-07-01", "2025-04-01"]
        assert [row["Post end"] for row in rows] == ["2025-07-01", "6/1/2025"]
        assert "Holdout mean gap" not in rows[0]
        # July has gap -30-100*w, 20 fewer trucks than the Q2 mean at every w.
        margin = float(budget or 0)
        assert [float(row["Lowest gap"]) for row in rows] == pytest.approx([-73 - margin, -53 - margin])
        assert [float(row["Highest gap"]) for row in rows] == pytest.approx([-42.5 + margin, -22.5 + margin])
        assert [row["Includes zero"] for row in rows] == ["No", "Yes" if budget else "No"]
        assert ("Prediction error" in rows[0]) == (budget is not None)
    else:
        report = output.read_text(encoding="utf-8")
        assert "**Prediction error**" in report
        assert "**Units** trucks per weekday" in report
        assert "**Fitted series file** quarter-fit.csv" in report
        assert "| Window |" in report
        assert "| Prediction error |" not in report
        assert r"| Q3 \| review |" in report and "| 2025 Q2 |" in report
        assert series.is_file()


def test_paired_exports_mark_the_window_union_and_use_the_full_fit(
    panel: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    windows = tmp_path / "report-windows.csv"
    windows.write_text(
        "Quarter , Post Start , post_end\n"
        "July,7/1/2025,2025/07/01\n"
        "\n"
        "April-May,4/1/2025,2025-05-01\n"
        "May,2025/05/01,5/1/2025\n",
        encoding="utf-8-sig",
    )
    scenarios = tmp_path / "report.csv"
    series = tmp_path / "fitted.csv"
    args = fit_args(panel) + [
        "--windows", str(windows), "--holdout", "2/1/2025", "2025/03/01",
        "--prediction-errors", "25", "--spillover-caps", "0", "50",
        "--export-scenarios", str(scenarios), "--export-series", str(series),
    ]
    assert main(args) == 0
    summary, holdout, scenario_location, series_location = capsys.readouterr().out.splitlines()
    assert summary == "Zero is possible in 2 of 6 scenarios."
    assert holdout == "Holdout mean gap: +31.000 trucks per weekday."
    assert Path(scenario_location.removeprefix("Wrote scenarios to ")) == scenarios
    assert Path(series_location.removeprefix("Wrote series for one best fit to ")) == series

    with series.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == ["period", "phase", "treated", "synthetic", "gap", "treated_unit", "units"]
        fitted = list(reader)
    assert [(row["period"], row["phase"]) for row in fitted] == [
        ("2025-01-01", "fit"), ("2/1/2025", "fit"), ("2025/03/01", "fit"),
        ("2025-04-01", "post"), ("2025-05-01", "post"), ("6/1/2025", "unused"), ("2025-07-01", "post"),
    ]
    assert {row["treated_unit"] for row in fitted} == {"NB01"}
    assert {row["units"] for row in fitted} == {"trucks per weekday"}
    # The pre-period gaps are 100*w - c for c = 50, 20 and 18. The minimax
    # weight w on ÉB02 balances the two extreme gaps: (50 + 18) / 200 = 0.34.
    east_weight = Fraction(50 + 18, 200)
    west_counts = [1300, 1325, 1340, 1475, 1495, 1435, 1345]
    observed = [1250, 1305, 1322, 1470, 1485, 1420, 1315]
    expected_fit = [west + east_weight * delta for west, delta in zip(west_counts, [-100] * 3 + [100] * 4)]
    assert [float(row["treated"]) for row in fitted] == observed
    assert [float(row["synthetic"]) for row in fitted] == pytest.approx(expected_fit)
    assert [float(row["gap"]) for row in fitted] == pytest.approx(
        [actual - synthetic for actual, synthetic in zip(observed, expected_fit)],
    )

    rows = read_scenarios(scenarios)
    expected_windows = [
        ("July", "2025-07-01", "2025-07-01"),
        ("April-May", "2025-04-01", "2025-05-01"),
        ("May", "2025-05-01", "2025-05-01"),
    ]
    assert [(row["Window"], row["Post start"], row["Post end"]) for row in rows] == [
        window for window in expected_windows for _ in range(2)
    ]
    assert {row["Donors allowed to rise"] for row in rows} == {"ÉB02"}
    assert [float(row["Spillover cap per donor"]) for row in rows] == [0, 50] * 3
    # Fit cap 25 restricts w to [0.25, 0.43]. Before spillover or added
    # prediction error, the gaps are -30-100*w, -7.5-100*w and -10-100*w.
    # The minimum uses w=0.43, the maximum w=0.25. A rise of 50 adds
    # 50*w at the maximum, and the prediction allowance adds 25 on either side.
    assert [float(row["Lowest gap"]) for row in rows] == pytest.approx([-98, -98, -75.5, -75.5, -78, -78])
    assert [float(row["Highest gap"]) for row in rows] == pytest.approx([-30, -17.5, -7.5, 5, -10, 2.5])
    assert [row["Includes zero"] for row in rows] == ["No", "No", "No", "Yes", "No", "Yes"]


def test_holdout_does_not_apply_a_prediction_error_budget_implicitly(
    panel: Path, tmp_path: Path,
) -> None:
    output = tmp_path / "holdout.csv"
    assert main(fit_args(panel) + ["--post", "2025-05-01", "--holdout", "2/1/2025", "2025/03/01"]
                + scenario_args(output)) == 0
    row, = read_scenarios(output)
    assert float(row["Holdout mean gap"]) == pytest.approx(31)
    assert float(row["Highest gap"]) == pytest.approx(-22.5)
    assert row["Includes zero"] == "No"


@pytest.mark.parametrize(("start", "expected_gap", "warns"), [
    ("2/1/2025", 31, True),
    ("2025/03/01", 17, False),
])
def test_holdout_warns_when_only_one_training_row(
    panel: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str],
    start: str, expected_gap: float, warns: bool,
) -> None:
    output = tmp_path / "holdout.csv"
    assert main(fit_args(panel) + ["--post", "2025-05-01", "--holdout", start, "2025/03/01"]
                + scenario_args(output)) == 0
    row, = read_scenarios(output)
    assert float(row["Holdout mean gap"]) == pytest.approx(expected_gap)

    captured = capsys.readouterr()
    assert "Holdout mean gap:" in captured.out
    if warns:
        warning = captured.err.replace("\\", "/")
        assert warning.startswith(f"Warning: {panel.as_posix()}: line 5, column 1 (--holdout START)")
        assert len(warning.splitlines()) == 1
        assert "only one training row" in warning
        assert "Choose a later holdout start with at least two earlier panel rows." in warning
    else:
        assert captured.err == ""


def test_markdown_shows_multiple_budgets_in_the_table(
    panel: Path, tmp_path: Path,
) -> None:
    output = tmp_path / "predictions.md"
    assert main(fit_args(panel) + ["--post", "2025-05-01", "--prediction-errors", "0", "22.4999", "25"]
                + scenario_args(output)) == 0
    report = output.read_text(encoding="utf-8")
    assert "| Prediction error |" in report
    assert "| -53.0 | -22.5 | No |" in report
    assert "| -75.5 | -0.0001 | No |" in report
    assert "| -78.0 | 2.5 | Yes |" in report
    assert report.count("**Units**") == 1


@pytest.mark.parametrize(("treated", "endpoint", "sign"), [
    ("NB01", "Highest gap", 1),
    ("EB02", "Lowest gap", -1),
])
def test_prediction_bounds_keep_the_sign_of_a_cancelling_mean(
    tmp_path: Path, treated: str, endpoint: str, sign: int,
) -> None:
    panel = tmp_path / "third.csv"
    panel.write_text("month,NB01,EB02\n2025-12,100,100\n2026-01,100,100\n"
                     "2026-02,100,100\n2026-03,100,101\n", encoding="utf-8")
    output = tmp_path / "third-report.csv"
    budgets = ["0.3333333333333333", "0.33333333333333337"]
    assert main([
        str(panel), "--treated", treated, "--fit-end", "2025-12", "--post", "2026-01", "2026-02", "2026-03",
        "--units", "trucks per weekday", "--spillover-caps", "0", "--export-scenarios", str(output),
        "--prediction-errors", *budgets,
    ]) == 0

    # Three exact differences with one donor give an exact mean of -1/3 or +1/3.
    # The two binary64 budgets straddle 1/3, even though the first equals float(1/3).
    rows = read_scenarios(output)
    expected = [float(sign * (Fraction(float(budget)) - Fraction(1, 3))) for budget in budgets]
    assert [float(row[endpoint]) for row in rows] == pytest.approx(expected, rel=1e-12, abs=0)
    assert [row["Includes zero"] for row in rows] == ["No", "Yes"]


def test_log_index_base_must_precede_holdout(
    panel: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    output = tmp_path / "logged.csv"
    with pytest.raises(SystemExit) as error:
        main(fit_args(panel)[:-2] + ["--log-index", "2/1/2025", "--post", "2025-04-01",
                                    "--holdout", "2025-02-01", "2025/03/01"] + scenario_args(output))
    assert error.value.code == 2
    assert "--log-index period must come before --holdout START" in capsys.readouterr().err
    assert not output.exists()


@pytest.mark.parametrize(("record", "column", "field"), [
    ("Quarter-X,2025-05-01,2025-04-01", 3, "post_end"),
    ("Quarter-X,2025-05-02,2025-06-01", 2, "post_start"),
    ("Quarter-X,2025-04-01,", 3, "post_end"),
    ("Quarter-X,2025-03-01,2025-04-01", 2, "post_start"),
])
def test_bad_window_rows_identify_the_input_field(
    panel: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], record: str, column: int, field: str,
) -> None:
    windows = tmp_path / "windows.csv"
    windows.write_text(f"quarter,post_start,post_end\n\n{record}\n", encoding="utf-8-sig")
    output = tmp_path / "report.csv"
    with pytest.raises(SystemExit) as error:
        main(fit_args(panel) + ["--windows", str(windows)] + scenario_args(output))
    assert error.value.code == 2
    stderr = capsys.readouterr().err
    assert f"{windows}: line 3, column {column}" in stderr
    assert field in stderr
    assert not output.exists()


@pytest.mark.parametrize(("extra", "flag"), [
    (["--holdout", "2/1/2025", "2025-04-01"], "--holdout"),
    (["--holdout", "2025/03/01", "2/1/2025"], "--holdout"),
    (["--holdout", "2025-01-01", "2/1/2025"], "--holdout"),
    (["--prediction-errors", "-1"], "--prediction-errors"),
    (["--prediction-errors", "nan"], "--prediction-errors"),
])
def test_invalid_holdout_and_error_values_write_no_report(
    panel: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], extra: list[str], flag: str,
) -> None:
    output = tmp_path / "report.csv"
    with pytest.raises(SystemExit) as error:
        main(fit_args(panel) + ["--post", "2025-04-01"] + scenario_args(output) + extra)
    assert error.value.code == 2
    assert flag in capsys.readouterr().err.splitlines()[-1]
    assert not output.exists()


@pytest.mark.parametrize(("options", "export", "expected"), [
    (["--post", "2025-04-01", "--windows", "windows.csv"], True, "--post"),
    (["--windows", "windows.csv", "--export-series", "series.csv"], False, "--windows"),
    (["--windows", "windows.csv"], False, "--windows"),
    (["--post", "2025-04-01", "--prediction-errors", "25"], False, "--prediction-errors"),
])
def test_new_options_require_a_single_scenario_export(
    panel: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch,
    options: list[str], export: bool, expected: str,
) -> None:
    monkeypatch.chdir(tmp_path)
    output = tmp_path / "report.csv"
    args = fit_args(panel) + options
    if export:
        args += scenario_args(output)
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 2
    assert expected in capsys.readouterr().err.splitlines()[-1]
    assert list(tmp_path.iterdir()) == [panel]
