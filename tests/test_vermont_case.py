import shlex
from pathlib import Path


CASE = Path(__file__).resolve().parents[1] / "docs" / "case-vermont-power.md"


def test_vermont_workbook_setup_activates_a_seeded_venv_before_pip() -> None:
    lines = CASE.read_text(encoding="utf-8").splitlines()
    install = lines.index("python -m pip install openpyxl")
    setup = lines[:install]
    creation = [index for index, line in enumerate(setup)
                if line.startswith("uv venv ") and "--seed" in shlex.split(line)]
    assert creation, "Create a virtual environment with pip before installing openpyxl"
    assert ". .venv/bin/activate" in setup[creation[0] + 1:]


def test_vermont_workbook_download_uses_the_dated_snapshot() -> None:
    lines = CASE.read_text(encoding="utf-8").replace("\\\n", "").splitlines()
    download = next(line for line in lines if line.startswith("curl "))
    assert shlex.split(download)[-1] == (
        "https://web.archive.org/web/20261011120502id_/"
        "https://www.eia.gov/electricity/data/state/annual_generation_state.xlsx"
    )
