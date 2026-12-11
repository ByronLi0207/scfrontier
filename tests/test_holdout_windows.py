import csv
import math
from pathlib import Path

import pytest

from scfrontier.cli import main


@pytest.fixture
def inputs(tmp_path):
    panel = tmp_path / "counts.csv"
    panel.write_text(
        'Report date,Screen-041,North bypass,South bypass,Note\n'
        '2025-01-01,"1,200","1,000","2,000",checked\n'
        '2025-02-01,"1,200","1,000","2,000",checked\n'
        '\n'
        '2025-03-01,"1,192","1,000","2,000",checked\n'
        '2025-04-01,"1,202","1,000","2,000",checked\n'
        '2025-05-01,"1,220","1,000","2,000",checked\n'
        '2025-06-01,"1,240","1,000","2,000",checked\n',
        encoding="utf-8-sig",
    )
    windows = tmp_path / "checks.csv"
    windows.write_text(
        " Holdout End , WINDOW ,Holdout START\n"
        "2025/06/01,Late | review,5/1/2025\n"
        "\n"
        "4/1/2025,Early,2025-03-01\n",
        encoding="utf-8-sig",
    )
    return windows, [str(panel), "--treated", "screen-041", "--fit-end", "6/1/2025", "--exclude", "Note",
                     "--holdout-windows", str(windows)]


@pytest.mark.parametrize("suffix", ["csv", "md"])
def test_historical_holdouts_refit_and_report_absolute_mean(inputs, tmp_path, capsys, suffix):
    _, args = inputs
    output = tmp_path / f"gaps.{suffix}"
    assert main(args + ["--units", "trucks per weekday", "--export-holdouts", str(output)]) == 0
    summary, location = capsys.readouterr().out.splitlines()
    assert summary == "Largest absolute mean gap across 2 holdout windows: 33.000 trucks per weekday."
    assert Path(location.removeprefix("Wrote holdout table to ")) == output

    # Constant donor columns span all values from 1000 to 2000. The best
    # minimax prediction is the midpoint of the observed training extremes.
    late_gap = (1220 + 1240) / 2 - (1192 + 1202) / 2
    early_gap = ((1192 - 1200) + (1202 - 1200)) / 2
    if suffix == "csv":
        assert output.read_bytes().startswith(b"\xef\xbb\xbf")
        with output.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            assert reader.fieldnames == ["Treated unit", "Window", "Training ends", "Holdout start", "Holdout end",
                                         "Mean gap", "Absolute mean gap", "Units"]
            rows = list(reader)
        assert [(row["Treated unit"], row["Window"], row["Training ends"], row["Holdout start"],
                 row["Holdout end"], row["Units"]) for row in rows] == [
            ("Screen-041", "Late | review", "2025-04-01", "2025-05-01", "2025-06-01", "trucks per weekday"),
            ("Screen-041", "Early", "2025-02-01", "2025-03-01", "2025-04-01", "trucks per weekday"),
        ]
        assert [float(row["Mean gap"]) for row in rows] == pytest.approx([late_gap, early_gap])
        assert [float(row["Absolute mean gap"]) for row in rows] == pytest.approx([abs(late_gap), abs(early_gap)])
    else:
        report = output.read_text(encoding="utf-8")
        assert "**Panel file** counts.csv" in report
        assert "**Holdout windows file** checks.csv" in report
        assert "**Treated unit** Screen-041" in report
        assert report.count("trucks per weekday") == 1
        assert "**Donors** North bypass, South bypass" in report
        assert "**Last eligible holdout period** 2025-06-01" in report
        assert "**scfrontier version**" in report
        assert f"| Late \\| review | 2025-04-01 | 2025-05-01 | 2025-06-01 | {late_gap:+.3f} | {abs(late_gap):.3f} |" in report
        assert f"| Early | 2025-02-01 | 2025-03-01 | 2025-04-01 | {early_gap:+.3f} | {abs(early_gap):.3f} |" in report


def test_historical_holdouts_warn_when_only_one_training_row(inputs, tmp_path, capsys):
    windows, args = inputs
    windows.write_text(
        " Holdout End , WINDOW ,Holdout START\n"
        "2025/06/01,Late,5/1/2025\n"
        "\n"
        "2025/03/01,Early,2/1/2025\n",
        encoding="utf-8-sig",
    )
    output = tmp_path / "gaps.csv"
    assert main(args + ["--units", "truck count", "--export-holdouts", str(output)]) == 0
    error = capsys.readouterr().err.replace("\\", "/")
    assert len(error.splitlines()) == 1
    assert f"Warning: {windows.as_posix()}: line 4, column 3 ('Holdout START')" in error
    assert "Holdout 'Early' has only one training row" in error
    assert "at least two earlier panel rows" in error
    with output.open(encoding="utf-8-sig", newline="") as handle:
        late, early = csv.DictReader(handle)
    assert late["Window"] == "Late"
    assert early["Window"] == "Early"
    assert early["Training ends"] == "2025-01-01"
    assert float(early["Mean gap"]) == pytest.approx(-4.0)


def test_log_index_uses_a_training_base(inputs, tmp_path, capsys):
    _, args = inputs
    output = tmp_path / "gaps.csv"
    assert main(args + ["--log-index", "1/1/2025", "--export-holdouts", str(output)]) == 0
    with output.open(encoding="utf-8-sig", newline="") as handle:
        late, early = csv.DictReader(handle)
    assert late["Units"] == early["Units"] == "log points"
    expected = 50 * math.log((1192 / 1200) * (1202 / 1200))
    assert float(early["Mean gap"]) == pytest.approx(expected)
    with pytest.raises(SystemExit, match="2"):
        main(args + ["--log-index", "2025-03-01", "--export-holdouts", str(tmp_path / "rejected.csv")])
    assert "line 4, column 3 ('Holdout START'): holdout must start after --log-index" in capsys.readouterr().err
    assert not (tmp_path / "rejected.csv").exists()


@pytest.mark.parametrize(("row", "column", "message"), [
    ("New,2025-01-01,2025-02-01", 2, "no earlier period for training"),
    ("New,2025-04-01,2025-03-01", 3, "end comes before start"),
    ("New,2025-03-01,2025-06-01", 3, "end comes after --fit-end"),
    ("New,2025-03-01,2025-05-01", 3, "same number of panel rows"),
    ("New,2025-03-01,2025-02-30", 3, "invalid date"),
    ("New,2025-03-01,", 3, "missing value"),
    ("Early,2025-04-01,2025-05-01", 1, "duplicate window"),
])
def test_bad_window_reports_source_without_writing(inputs, tmp_path, capsys, row, column, message):
    windows, args = inputs
    windows.write_text(f"window,holdout_start,holdout_end\nEarly,2025-03-01,2025-04-01\n\n{row}\n", encoding="utf-8")
    args[args.index("--fit-end") + 1] = "2025-05-01"
    output = tmp_path / "gaps.csv"
    with pytest.raises(SystemExit, match="2"):
        main(args + ["--units", "truck count", "--export-holdouts", str(output)])
    error = capsys.readouterr().err
    assert f"{windows}: line 4, column {column}" in error
    assert message in error
    assert not output.exists()


@pytest.mark.parametrize(("options", "message"), [
    ([], "use --holdout-windows and --export-holdouts together"),
    (["--export-holdouts", "gaps.csv"], "set --units for a holdout table"),
    (["--export-holdouts", "gaps.csv", "--fit-cap", "0"], "Remove it when using --holdout-windows"),
    (["--export-holdouts", "gaps.txt"], "use a .csv or .md path"),
])
def test_holdout_options_reject_incomplete_or_unused_arguments(inputs, capsys, options, message):
    _, args = inputs
    with pytest.raises(SystemExit, match="2"):
        main(args + options)
    assert message in capsys.readouterr().err


def test_holdout_report_keeps_existing_output(inputs, tmp_path, capsys):
    _, args = inputs
    output = tmp_path / "gaps.md"
    output.write_text("Earlier analysis", encoding="utf-8")
    with pytest.raises(SystemExit, match="2"):
        main(args + ["--units", "truck count", "--export-holdouts", str(output)])
    assert f"{output}: file already exists" in capsys.readouterr().err
    assert output.read_text(encoding="utf-8") == "Earlier analysis"
