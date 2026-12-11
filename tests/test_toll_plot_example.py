import os
import shutil
import subprocess
from pathlib import Path

import pytest

from scfrontier.cli import main


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
RSCRIPT = shutil.which("Rscript")
pytestmark = pytest.mark.skipif(RSCRIPT is None, reason="The traffic plot example uses base R")


def plot(source: Path, toll_month: str, destination: Path) -> subprocess.CompletedProcess[str]:
    assert RSCRIPT is not None
    return subprocess.run(
        [RSCRIPT, "--vanilla", str(EXAMPLES / "plot-toll-series.R"), str(source), toll_month, str(destination)],
        capture_output=True, encoding="utf-8", env={**os.environ, "LC_ALL": "C"},
    )


def test_plots_the_exported_monthly_toll_series(tmp_path: Path) -> None:
    series = tmp_path / "toll-fit.csv"
    destination = tmp_path / "toll-fit.png"
    assert main([
        str(EXAMPLES / "toll-monthly.csv"), "--treated", "NB01", "--fit-end", "2025-12", "--post",
        "2026-01", "2026-02", "2026-03", "--fit-cap", "60", "--rise", "EB02", "WB03",
        "--units", "trucks per weekday", "--spillover-caps", "0", "100", "200", "400",
        "--export-scenarios", str(tmp_path / "toll-2026q1.md"), "--export-series", str(series),
    ]) == 0
    result = plot(series, "2026-01", destination)
    assert result.returncode == 0, result.stderr
    summary, location = result.stdout.splitlines()
    assert summary == "Plotted observed and synthetic traffic for NB01. Toll starts 2026-01."
    assert location.replace("\\", "/") == f"Wrote plot to {destination.as_posix()}"
    assert destination.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_plot_accepts_edited_csv_exports_and_preserves_the_station_key(tmp_path: Path) -> None:
    source = tmp_path / "series.csv"
    source.write_text(
        ' PERIOD , Treated , SYNTHETIC , TREATED UNIT , UNITS\n'
        '02/28/2026,1280,1300,003,heavy trucks per weekday\n\n'
        '2026/1/31,"1,250.5","1,200",003,heavy trucks per weekday\n'
        '2025-12-31,1210,1190,003,heavy trucks per weekday\n',
        encoding="utf-8-sig",
    )
    destination = tmp_path / "edited.png"
    result = plot(source, "01/10/2026", destination)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[0] == "Plotted observed and synthetic traffic for 003. Toll starts 2026-01."
    assert destination.is_file()


@pytest.mark.parametrize(("record", "column", "message"), [
    ("2026-02-31,120,115,TOL-041,trucks per weekday", "period", "Use a valid month or date"),
    ('2026-02,120,"12,50",TOL-041,trucks per weekday', "synthetic", "standard thousands groups"),
    ("2026-02,120,115,TOL-041,trucks per hour", "units", "Use one nonempty value"),
    ("2026-02,1,200,115,TOL-041,trucks per weekday", "6", "quote values containing commas"),
])
def test_plot_errors_name_source_and_fix(tmp_path: Path, record: str, column: str, message: str) -> None:
    source = tmp_path / "series.csv"
    source.write_text(
        "period,treated,synthetic,treated_unit,units\n"
        "2026-01,130,115,TOL-041,trucks per weekday\n\n"
        f"{record}\n",
        encoding="utf-8-sig",
    )
    destination = tmp_path / "plot.png"
    result = plot(source, "2026-02", destination)
    assert result.returncode != 0
    assert f"{source.as_posix()}: line 4, column {column}" in result.stderr.replace("\\", "/")
    assert message in result.stderr
    assert not destination.exists()


def test_plot_checks_toll_month_and_keeps_existing_output(tmp_path: Path) -> None:
    source = tmp_path / "series.csv"
    source.write_text(
        "period,treated,synthetic,treated_unit,units\n"
        "2026-01,130,115,TOL-041,trucks per weekday\n"
        "2026-02,140,120,TOL-041,trucks per weekday\n",
        encoding="utf-8",
    )
    destination = tmp_path / "plot.png"
    invalid = plot(source, "2026-03", destination)
    assert invalid.returncode != 0
    assert "toll month 2026-03 must be a valid month within the series" in invalid.stderr
    assert not destination.exists()

    destination.write_bytes(b"existing")
    existing = plot(source, "2026-02", destination)
    assert existing.returncode != 0
    assert "choose a new output path ending in .png" in existing.stderr
    assert destination.read_bytes() == b"existing"
