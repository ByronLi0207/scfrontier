import csv
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from scfrontier.cli import main


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
RSCRIPT = shutil.which("Rscript")
pytestmark = pytest.mark.skipif(RSCRIPT is None, reason="The traffic ledger example uses base R")


def convert(source: Path, destination: Path) -> subprocess.CompletedProcess[str]:
    assert RSCRIPT is not None
    return subprocess.run(
        [RSCRIPT, "--vanilla", str(EXAMPLES / "pivot-toll-ledger.R"), str(source), str(destination)],
        capture_output=True, encoding="utf-8", env={**os.environ, "LC_ALL": "C"},
    )


def test_toll_ledger_example_recreates_monthly_panel(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    destination = tmp_path / "toll-panel.csv"
    result = convert(EXAMPLES / "toll-monthly-ledger.csv", destination)
    assert result.returncode == 0, result.stderr
    conclusion, path_line = result.stdout.splitlines()
    assert conclusion == "Converted 390 observations to 39 months and 10 screenlines."
    assert path_line.replace("\\", "/") == f"Wrote panel to {destination.as_posix()}"
    with (EXAMPLES / "toll-monthly.csv").open(encoding="utf-8", newline="") as wide:
        with destination.open(encoding="utf-8-sig", newline="") as converted:
            expected, actual = csv.reader(wide), csv.reader(converted)
            assert next(expected)[1:] == next(actual)[1:]
            for old, new in zip(expected, actual, strict=True):
                assert new == [cell.replace(",", "") for cell in old]

    assert main([
        str(destination), "--treated", "NB01", "--fit-end", "2025-12", "--post",
        "2026-01", "2026-02", "2026-03", "--fit-cap", "60", "--rise", "EB02", "WB03",
        "--units", "trucks per weekday", "--spillover-caps", "0", "100", "200", "400",
        "--export-scenarios", str(tmp_path / "toll-2026q1.md"),
    ]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "Zero is possible at 2 of 4 spillover caps."


def test_toll_ledger_accepts_export_headers_dates_and_thousands(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.csv"
    ledger.write_text(
        ' Report Month , SCREENLINE ID , Avg Weekday HGV\n'
        '02/28/2026,003,"1,250.5"\n\n'
        '2026-01-31,Diversion É,110.25\n'
        '2026/2/1,Diversion É,115\n'
        '2026-01,003,1200\n',
        encoding="utf-8-sig",
    )
    destination = tmp_path / "panel.csv"
    result = convert(ledger, destination)
    assert result.returncode == 0, result.stderr
    assert destination.read_bytes().startswith(b"\xef\xbb\xbf")
    with destination.open(encoding="utf-8-sig", newline="") as panel:
        assert list(csv.reader(panel)) == [
            ["month", "003", "Diversion É"], ["2026-01", "1200", "110.25"],
            ["2026-02", "1250.5", "115"],
        ]


@pytest.mark.parametrize(("bad_row", "location", "message"), [
    ('2026-02,003,"12,50",trucks per weekday', "line 4, column 3", "standard thousands groups"),
    ("2026-02-31,003,1300,trucks per weekday", "line 4, column 1", "Use a valid month or date"),
    ("01/31/2026,003,1300,trucks per weekday", "line 4, column 2", "one observation"),
    ("2026-02,003,1300,trucks per hour", "line 4, column 4", "Keep one unit"),
    ("2026-02,003,1300,trucks per weekday", "line 4, column 2", "Diversion in 2026-02"),
    ("2026-02,003,1,300,trucks per weekday", "line 4, column 5", "quote numbers"),
])
def test_toll_ledger_errors_name_source_and_fix(
    tmp_path: Path, bad_row: str, location: str, message: str,
) -> None:
    source = tmp_path / "ledger.csv"
    source.write_text(
        "Month,screenline_id,avg_weekday_hgv,unit\n"
        "2026-01,003,1250,trucks per weekday\n\n"
        f"{bad_row}\n2026-01,Diversion,1200,trucks per weekday\n",
        encoding="utf-8",
    )
    destination = tmp_path / "panel.csv"
    result = convert(source, destination)
    assert result.returncode != 0
    assert f"{source.as_posix()}: {location}" in result.stderr.replace("\\", "/")
    assert message in result.stderr
    assert not destination.exists()
