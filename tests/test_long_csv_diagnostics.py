import csv
from pathlib import Path

import pytest

from scfrontier.cli import main


def test_long_panel_preserves_exact_quoted_headers(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    source = tmp_path / "padded-headers.csv"
    source.write_bytes(
        (
            'Station,Month," Tonnage ",Tonnage,"Notes, archive"\r\n'
            'River Gate,2026-01,100,190,Final\r\n'
            'Hill Gate,2026-01,100,190,Final\r\n\r\n'
            'River Gate,2026-02,110,110,"Note, checked"\r\n'
            'Hill Gate,2026-02,130,185,Final\r\n'
        ).encode("utf-8-sig")
    )
    args = [str(source), "--treated", "River Gate", "--fit-end", "2026-01", "--post", "2026-02",
            "--rise", "Hill Gate", "--units", "tonnes"]
    assert main(args + ["--long", 'station,month," Tonnage "']) == 0
    output = capsys.readouterr().out
    assert "and ' Tonnage ' for values." in output
    assert "Allowing spillover of up to 20.000 tonnes per donor" in output

    assert main(args + ["--long", "station,month,Tonnage"]) == 0
    output = capsys.readouterr().out
    assert "and 'Tonnage' for values." in output
    assert "Allowing spillover of up to 75.000 tonnes per donor" in output


@pytest.mark.parametrize(("filter_header", "alias_column", "extension"), [
    ("Meter Channel", True, "md"),
    ("meter_channel", False, "csv"),
], ids=["exact-header", "unique-alias"])
def test_long_panel_selects_one_meter_channel_for_the_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], filter_header: str, alias_column: bool, extension: str,
) -> None:
    source = tmp_path / "electricity.csv"
    report = tmp_path / f"scenarios.{extension}"
    series = tmp_path / "series.csv"
    rows = [
        ["Building", "Week Ending", "kWh", "Meter Channel"],
        ["Orchard", "2026-12-06", "930", "GRID_IMPORT"],
        ["Orchard", "2026-12-06", "400", "HVAC_SUBMETER"],
        ["North", "2026-12-06", "1000", "GRID_IMPORT"],
        ["North", "2026-12-06", "500", "HVAC_SUBMETER"],
        ["Orchard", "2026-11-29", "900", "GRID_IMPORT"],
        ["Orchard", "2026-11-29", "400", "HVAC_SUBMETER"],
        ["North", "2026-11-29", "900", "GRID_IMPORT"],
        ["North", "2026-11-29", "400", "HVAC_SUBMETER"],
    ]
    if alias_column:
        reversed_codes = {"GRID_IMPORT": "HVAC_SUBMETER", "HVAC_SUBMETER": "GRID_IMPORT"}
        rows[0].append("meter_channel")
        for row in rows[1:]:
            row.append(reversed_codes[row[-1]])
    with source.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerows(rows)

    assert main([str(source), "--long", "Building,Week Ending,kWh",
                 "--long-filter", filter_header, "GRID_IMPORT", "--treated", "Orchard",
                 "--fit-end", "2026-11-29", "--post", "2026-12-06", "--rise", "North",
                 "--units", "kWh/week", "--spillover-caps", "0", "70",
                 "--export-scenarios", str(report), "--export-series", str(series)]) == 0
    output = capsys.readouterr().out
    assert "Long CSV filter: 'Meter Channel' = 'GRID_IMPORT'" in output
    assert "Zero is possible at 1 of 2 spillover caps." in output
    if extension == "md":
        markdown = report.read_text(encoding="utf-8")
        assert r"- **Long CSV filter** 'Meter Channel' = 'GRID\_IMPORT'" in markdown
        assert "| 0.0 | -70.0 | -70.0 | No |" in markdown
    else:
        with report.open(encoding="utf-8-sig", newline="") as handle:
            first = next(csv.DictReader(handle))
        assert first["Input file"] == "electricity.csv"
        assert first["Long CSV filter"] == "'Meter Channel' = 'GRID_IMPORT'"
        assert first["Lowest gap"] == "-70.0"
    with series.open(encoding="utf-8-sig", newline="") as handle:
        assert [(row["phase"], row["gap"]) for row in csv.DictReader(handle)] == [
            ("fit", "0.0"), ("post", "-70.0"),
        ]


@pytest.mark.parametrize(("contents", "location", "fix"), [
    ("Station,Month,Tonnage,Tonnage\n", "column 3 ('Tonnage'), column 4 ('Tonnage')",
     "Rename the duplicate headers"),
    ("Station,Month,Tonnage\nRiver Gate,2026-01,100\nHill Gate,2026-01,100\n"
     "River Gate,2026-01,101\n", "line 4, columns 1 ('Station') and 2 ('Month')",
     "Keep one observation per unit and period."),
    ("Station,Month,Tonnage\nRiver Gate,2026-01,100\nHill Gate,2026-01,100\n"
     "River Gate,2026-02,110\n", "line 4, column 2 ('Month')",
     "Add a row for 'Hill Gate' with period '2026-02' and a value in column 3 ('Tonnage')."),
    ("Station,Month,Tonnage\nRiver Gate,2026-01,100\nHill Gate,2026-01,100\n"
     "River Gate,,110\n", "line 4, column 2 ('Month')", "Enter a period label."),
    ("Station,Month,Tonnage\nRiver Gate,2026-01,100\nHill Gate,2026-01,100\n"
     "River Gate,2026-02\n", "line 4, column 3 ('Tonnage')", "Add the missing outcome value."),
    ("Station,Month,Tonnage\nRiver Gate,2026-01,100\nRiver Gate,2026-02,110\n",
     "line 2, column 1 ('Station')", "Add a donor unit with an observation for each period."),
], ids=["duplicate-headers", "duplicate-record", "missing-record", "missing-label", "short-record", "one-unit"])
def test_long_panel_diagnostic_identifies_source_and_repair(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], contents: str, location: str, fix: str,
) -> None:
    source = tmp_path / "tonnage.csv"
    source.write_text(contents, encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main([str(source), "--long", "Station,Month,Tonnage",
              "--treated", "River Gate", "--fit-end", "2026-01", "--post", "2026-02"])
    assert error.value.code == 2
    capture = capsys.readouterr()
    assert capture.out == ""
    assert location in capture.err
    assert fix in capture.err
