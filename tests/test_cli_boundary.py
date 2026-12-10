import csv
import math
from pathlib import Path

import pytest

from scfrontier.cli import main


def _arguments(tmp_path: Path, panel: str, *post: str) -> list[str]:
    path = tmp_path / "panel.csv"
    path.write_text(panel, encoding="utf-8")
    return [str(path), "--treated", "East", "--fit-end", "pre", "--post", *post,
            "--decline", "West"]


def test_zero_gap_report_at_default_slack(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = _arguments(tmp_path, "period,East,West\npre,0,0\npost,0,0\n", "post")
    assert main(args) == 0
    out = capsys.readouterr().out
    assert "Best fit, largest pre-period error: 0.000" in out
    assert "A gap of zero is possible at the best pre-period fit" in out


@pytest.mark.parametrize(("baseline", "treated", "donor"), [
    ("1e-250", "1e250", "1e249"),
    ("1e250", "1e-250", "1e-251"),
    ("1e308", "1e-15", "1e-16"),
])
def test_log_index_accepts_ratios_outside_normal_float_range(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], baseline: str, treated: str, donor: str,
) -> None:
    panel = f"period,East,West\npre,{baseline},{baseline}\npost,{treated},{donor}\n"
    assert main(_arguments(tmp_path, panel, "post") + ["--log-index", "pre"]) == 0
    capture = capsys.readouterr()
    assert f"Allowing spillover of up to {100 * math.log(10):.3f} log points per donor" in capture.out
    assert capture.err == ""


def test_log_index_error_locates_nonpositive_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    args = _arguments(tmp_path, "period,East,West\npre,4,4\n\npost,3,0\n", "post")
    with pytest.raises(SystemExit) as error:
        main(args + ["--log-index", "pre"])
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "line 4, column 3 ('West')" in message
    assert "omit --log-index" in message


@pytest.mark.parametrize("base_period", ["unused", "post"])
def test_log_index_rejects_periods_after_fit_end(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], base_period: str,
) -> None:
    args = _arguments(tmp_path, "period,East,West\npre,100,100\nunused,110,100\npost,120,100\n", "post")
    with pytest.raises(SystemExit) as error:
        main(args + ["--log-index", base_period])
    assert error.value.code == 2
    capture = capsys.readouterr()
    assert "--log-index period must be on or before --fit-end" in capture.err
    assert capture.out == ""


@pytest.mark.parametrize(("rows", "periods", "expected_gap"), [
    ("first,1.4e308,1.3e308\nsecond,1.6e308,1.5e308\n", ["first", "second"], f"{1.5e308 - 1.4e308:+.3f}"),
    ("first,1e16,0\nsecond,1,0\nthird,-1e16,0\n", ["first", "second", "third"], "+0.333"),
    ("first,5e-324,0\nsecond,5e-324,0\n", ["first", "second"], "+4.94e-324"),
    ("first,1e308,0\nsecond,1e308,0\nthird,-1e308,0\nfourth,-1e308,0\n",
     ["first", "second", "third", "fourth"], "+0.000"),
], ids=["overflow", "cancellation", "subnormal", "overflow-with-cancellation"])
def test_post_mean_remains_correct_at_extreme_scales(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], rows: str, periods: list[str], expected_gap: str,
) -> None:
    args = _arguments(tmp_path, f"period,East,West\npre,0,0\n{rows}", *periods)
    assert main(args) == 0
    capture = capsys.readouterr()
    assert f"Gap at the best fit (treated minus synthetic): {expected_gap}" in capture.out
    assert capture.err == ""


def test_export_recovers_finite_gap_after_intermediate_overflow(tmp_path: Path) -> None:
    args = _arguments(tmp_path, "period,East,West,Other\npre,0,100,0\n"
                      "unused,1.7e308,-1.7e308,1.6e308\npost,1,0,0\n", "post")
    export = tmp_path / "series.csv"
    assert main(args + ["--export-series", str(export)]) == 0
    with export.open(newline="", encoding="utf-8") as handle:
        _, unused, _ = list(csv.DictReader(handle))
    assert unused["phase"] == "unused"
    assert float(unused["synthetic"]) == 1.6e308
    assert float(unused["gap"]) == pytest.approx(1e307)


def test_report_keeps_small_weight_and_shift_that_explain_the_threshold(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    args = _arguments(tmp_path, "period,East,West,Other\npre,0,10000,0\npost,1,0,0\n", "post")
    assert main(args + ["--slack", "1"]) == 0
    out = capsys.readouterr().out
    assert "Allowing spillover of up to 10000.000 outcome units per donor" in out
    assert "Weights at the threshold: Other 1.000, West 0.0001" in out
    assert "Donor shifts at the threshold (approximate): West -10000.000" in out


@pytest.mark.parametrize(("fit_row", "slack"), [
    ("0,1e308,0", "0.1"),
    ("-1,1.7976931348623157e308,-1", "1"),
], ids=["shift-out-of-range", "outward-rounding-out-of-range"])
def test_unrepresentable_spillover_is_a_usage_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fit_row: str, slack: str,
) -> None:
    args = _arguments(tmp_path, f"period,East,West,Other\npre,{fit_row}\npost,1,0,0\n", "post")
    with pytest.raises(SystemExit) as error:
        main(args + ["--slack", slack])
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "exceeds floating-point range" in message
    assert "rescale" in message.lower()
