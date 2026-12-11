import csv
import re
from pathlib import Path

import pytest

from scfrontier.cli import main


@pytest.mark.parametrize(("options", "expected"), [([], 0.005), (["--fit-cap", "0.015123455"], 0.015)])
def test_printed_fit_cap_uses_report_precision(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], options: list[str], expected: float,
) -> None:
    panel = tmp_path / "cap.csv"
    panel.write_text("period,T,D\npre,100.005,100\npost,102,100\n", encoding="utf-8")
    args = [str(panel), "--treated", "T", "--fit-end", "pre", "--post", "post"]
    assert main(args + options) == 0
    cap = next(line for line in capsys.readouterr().out.splitlines() if line.startswith("Pre-period fit cap: "))
    value = cap.removeprefix("Pre-period fit cap: ")
    assert re.fullmatch(r"\d+\.\d{3}", value)
    assert float(value) == pytest.approx(expected, abs=0.0005)


@pytest.mark.parametrize(("extra_donors", "slack"), [(0, []), (3, ["--slack", "0"])],
                         ids=["exact-vertices", "rational-simplex"])
def test_zero_slack_uses_the_exact_best_fit_cap(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], extra_donors: int, slack: list[str],
) -> None:
    panel = tmp_path / "cap.csv"
    extras = "".join(f",D{i}" for i in range(extra_donors))
    before = ",101" * extra_donors
    after = ",100" * extra_donors
    panel.write_text(f"month,T,A,B,C{extras}\n2025-01,100,101,100,101{before}\n"
                     f"2025-02,100,100,102,101{before}\n2025-03,110,100,100,100{after}\n", encoding="utf-8")
    args = [str(panel), "--treated", "T", "--fit-end", "2025-02", "--post", "2025-03", "--decline", "C"]
    assert main(args + slack) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[0] == "No spillover in the allowed directions brings the gap to zero."
    assert "Without spillover, the gap ranges from +10.000 to +10.000" in out


def test_post_mean_preserves_gap_at_large_common_outcome_levels(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    panel = tmp_path / "mean.csv"
    series = tmp_path / "mean-fit.csv"
    panel.write_text("p,T,D\na,10000000000000000,10000000000000000\n"
                     "b,10000000000000000,10000000000000000\n"
                     "c,10000000000000002,10000000000000000\n", encoding="utf-8")
    assert main([str(panel), "--treated", "T", "--fit-end", "a", "--post", "b", "c",
                 "--export-series", str(series)]) == 0
    out = capsys.readouterr().out
    assert "Without spillover, the gap ranges from +1.000 to +1.000" in out
    with series.open(newline="", encoding="utf-8") as handle:
        post_gaps = [float(row["gap"]) for row in csv.DictReader(handle) if row["phase"] == "post"]
    assert post_gaps == [0, 2]


@pytest.mark.parametrize(("contents", "fit_end"), [
    ("p,T,A,B\npre,0,1,-1\npost,1,-1e16,1e16\n", "pre"),
    ("p,T,A,B,C\npre,0,6,-1,0\nlast,0,0,5,-2\npost,1,6e16,-1e16,0\n", "last"),
], ids=["opposing-outcomes", "nonbinary-weights"])
def test_export_preserves_gap_when_weighted_outcomes_cancel(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], contents: str, fit_end: str,
) -> None:
    panel = tmp_path / "cancel.csv"
    series = tmp_path / "cancel-fit.csv"
    panel.write_text(contents, encoding="utf-8")
    assert main([str(panel), "--treated", "T", "--fit-end", fit_end, "--post", "post", "--decline", "A",
                 "--export-series", str(series)]) == 0
    assert "Gap at one best fit (treated minus synthetic): +1.000" in capsys.readouterr().out
    with series.open(newline="", encoding="utf-8-sig") as handle:
        post = list(csv.DictReader(handle))[-1]
    assert post == {
        "period": "post", "phase": "post", "treated": "1.0", "synthetic": "0.0", "gap": "1.0",
        "treated_unit": "T", "units": "outcome units",
    }


def test_nonzero_csv_cell_that_underflows_to_zero_is_rejected(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    panel = tmp_path / "tiny.csv"
    panel.write_text("p,T,A\na,0,0\nb,1e-350,2e-350\n", encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main([str(panel), "--treated", "T", "--fit-end", "a", "--post", "b"])
    assert error.value.code == 2
    capture = capsys.readouterr()
    assert capture.out == ""
    assert f"{panel}: line 3, column 2 ('T')" in capture.err
    assert "1e-350" in capture.err
    assert "Rescale" in capture.err
