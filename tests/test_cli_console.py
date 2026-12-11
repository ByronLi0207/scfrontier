import csv
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("launcher", ["module", "console-script"])
@pytest.mark.parametrize(("encoding", "donor_label"), [
    ("cp1252", r"\u6771\u5074"),
    ("utf-8", "\u6771\u5074"),
])
def test_long_panel_report_handles_console_encodings(
    tmp_path: Path, launcher: str, encoding: str, donor_label: str,
) -> None:
    source = tmp_path / "meter-readings.csv"
    series = tmp_path / "series.csv"
    source.write_text(
        '" Station ","M\u00e9trica",Period\r\n'
        'R\u00e9seau Est,100,2026-01\r\n\r\n'
        '\u6771\u5074,100,2026-01\r\n'
        'R\u00e9seau Est,130,2026-02\r\n'
        '\u6771\u5074,110,2026-02\r\n',
        encoding="utf-8-sig", newline="",
    )
    if launcher == "module":
        command = [sys.executable, "-m", "scfrontier.cli"]
    else:
        executable = shutil.which("scfrontier", path=str(Path(sys.executable).parent))
        assert executable is not None, "Install the project to test the scfrontier console script."
        command = [executable]
    report = subprocess.run(
        [*command, str(source), "--long", "station,period,m\u00e9trica",
         "--treated", "R\u00e9seau Est", "--fit-end", "2026-01", "--post", "2026-02",
         "--export-series", str(series)],
        capture_output=True, encoding=encoding, env={**os.environ, "PYTHONIOENCODING": encoding},
    )
    assert report.returncode == 0, report.stderr
    assert not report.stderr
    assert "Treated unit: R\u00e9seau Est, 1 donor" in report.stdout
    assert "for periods, and 'M\u00e9trica' for values." in report.stdout
    assert f"Weights: {donor_label} 1.000" in report.stdout
    with series.open(encoding="utf-8-sig", newline="") as handle:
        _, post = csv.DictReader(handle)
    assert (post["treated_unit"], post["gap"]) == ("R\u00e9seau Est", "20.0")
