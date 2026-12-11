import csv
from pathlib import Path

import pytest

from scfrontier.cli import main


def test_long_decimal_comma_reads_weekly_spreadsheet_export(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    panel = Path(__file__).resolve().parents[1] / "examples" / "weekly-pickup-sales.csv"
    series = tmp_path / "fit.csv"

    assert main([str(panel), "--long", "Store,Week Ending,Net Sales", "--long-decimal-comma",
                 "--treated", "Market Square", "--fit-end", "2026-11-08", "--post", "2026-11-22", "2026-11-29",
                 "--decline", "Riverside", "--units", "thousand CAD/week", "--export-series", str(series)]) == 0
    output = capsys.readouterr().out
    assert "up to 8.500 thousand CAD/week per donor" in output
    assert "Gap at one best fit (treated minus synthetic): +4.250" in output
    assert "2026-11-29,post,130.25,125.75,4.5,Market Square,thousand CAD/week" in series.read_text(encoding="utf-8-sig")


def test_long_decimal_comma_preserves_grouped_values_and_quoted_fields(tmp_path: Path) -> None:
    panel = tmp_path / "grouped.csv"
    panel.write_bytes((
        'Site;Week;"Net, Sales";"net, sales"\r\n'
        '"Caf\u00e9; East";2026-10-18;1\u202f200,125;9999,000\r\n'
        'West;2026-10-18;1\u00a0200,125;9999,000\r\n'
        '"Caf\u00e9; East";2026-10-25;1 201,250;9999,000\r\n'
        'West;2026-10-25;1\u202f200,125;9999,000\r\n'
    ).encode("utf-8-sig"))
    series = tmp_path / "fit.csv"

    assert main([str(panel), "--long", 'Site,Week,"Net, Sales"', "--long-decimal-comma",
                 "--treated", "Caf\u00e9; East", "--fit-end", "2026-10-18", "--post", "2026-10-25",
                 "--export-series", str(series)]) == 0
    with series.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [(row["treated_unit"], row["treated"], row["gap"]) for row in rows] == [
        ("Caf\u00e9; East", "1200.125", "0.0"), ("Caf\u00e9; East", "1201.25", "1.125"),
    ]


@pytest.mark.parametrize(("cell", "message"), [
    ("", "empty cell"),
    ("1.234", "invalid decimal-comma number"),
    ("1\u202f23,45", "invalid decimal-comma number"),
    ("1 234\u202f567,89", "invalid decimal-comma number"),
    ("1,5e309", "expected a finite number"),
    ("1,5e-999", "too small to represent as a nonzero value"),
    ("1;25", "quote fields that contain semicolons"),
], ids=["blank", "decimal-point", "short-group", "mixed-spaces", "overflow", "underflow", "extra-separator"])
def test_long_decimal_comma_rejects_invalid_outcomes_with_a_source_location(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], cell: str, message: str,
) -> None:
    panel = tmp_path / "invalid.csv"
    series = tmp_path / "fit.csv"
    panel.write_text(
        "Site;Week;Volume\nEast;2026-10-18;1,25\nWest;2026-10-18;1,25\n"
        f"East;2026-10-25;{cell}\nWest;2026-10-25;1,25\n", encoding="utf-8",
    )

    with pytest.raises(SystemExit) as error:
        main([str(panel), "--long", "Site,Week,Volume", "--long-decimal-comma", "--treated", "East",
              "--fit-end", "2026-10-18", "--post", "2026-10-25", "--export-series", str(series)])
    assert error.value.code == 2
    output = capsys.readouterr().err
    assert f"{panel}: line 4, column" in output
    assert message in output
    assert not series.exists()


@pytest.mark.parametrize(("value", "expected"), [
    ('"1.200,25"', "Use a decimal point for fractions, such as 1200.25."),
    ("1e309", "Rescale any outcome values that exceed floating-point range."),
], ids=["localized-number", "overflow"])
def test_long_value_error_explains_how_to_fix_input(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], value: str, expected: str,
) -> None:
    panel = tmp_path / "flow.csv"
    panel.write_text(
        f"station,sample_day,mass\nUpstream,2025-07,{value}\nBypass,2025-07,1200.25\n"
        "Upstream,2025-08,1260.125\nBypass,2025-08,1300.50\n",
        encoding="utf-8",
    )

    with pytest.raises(SystemExit) as error:
        main([str(panel), "--long", "station,sample_day,mass", "--treated", "Upstream",
              "--fit-end", "2025-07", "--post", "2025-08", "--rise", "Bypass"])
    assert error.value.code == 2
    output = capsys.readouterr().err
    assert f"{panel}: line 2, column 3 ('mass')" in output
    assert expected in output


@pytest.mark.parametrize(("rows", "post", "line", "treated_line", "description", "rescale"), [
    (
        "Upstream,2025-07,1.2e308\nBypass,2025-07,-1.1e308\nUpstream,2025-08,1.2\nBypass,2025-08,1.4\n",
        ["2025-08"], 3, 2, "fit-period difference exceeds floating-point range", "smaller",
    ),
    (
        "Upstream,2025-07,1\nBypass,2025-07,1\nUpstream,2025-08,1.2e308\nBypass,2025-08,-1.1e308\n",
        ["2025-08"], 5, 4, "post-period difference exceeds floating-point range", "smaller",
    ),
    (
        "Upstream,2025-07,0\nBypass,2025-07,0\nUpstream,2025-08,5e-324\nBypass,2025-08,0\n"
        "Upstream,2025-09,0\nBypass,2025-09,0\n",
        ["2025-08", "2025-09"], 5, 4, "post-period difference is too small to represent", "larger",
    ),
], ids=["fit-overflow", "post-overflow", "post-mean-underflow"])
def test_long_outcome_difference_error_locates_compared_values(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], rows: str, post: list[str],
    line: int, treated_line: int, description: str, rescale: str,
) -> None:
    panel = tmp_path / "flow.csv"
    panel.write_text("station,sample_day,mass\n" + rows, encoding="utf-8")

    with pytest.raises(SystemExit) as error:
        main([str(panel), "--long", "station,sample_day,mass", "--treated", "Upstream",
              "--fit-end", "2025-07", "--post", *post, "--rise", "Bypass"])
    assert error.value.code == 2
    output = capsys.readouterr().err
    assert f"{panel}: line {line}, column 3 ('mass')" in output
    assert f"treated unit 'Upstream' (line {treated_line}, column 3)" in output
    assert description in output
    assert f"Rescale the outcome values so their magnitudes are {rescale}." in output
