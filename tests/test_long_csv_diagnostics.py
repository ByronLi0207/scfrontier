import csv
from pathlib import Path

import pytest

from scfrontier.cli import main


def test_long_panel_selects_dinner_plate_waste_from_the_original_export(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    source = Path(__file__).resolve().parents[1] / "examples" / "weekly-dining-waste.csv"
    report = tmp_path / "dining.csv"

    assert main([str(source), "--long", "Hall,Week Ending,Kilograms",
                 "--long-filter", "Waste Stream", "PLATE_WASTE", "--long-filter", "meal_period", "DINNER",
                 "--treated", "Maple Hall", "--fit-end", "2026-11-08", "--post", "2026-11-22", "2026-11-29",
                 "--rise", "River Hall", "--units", "kg/week", "--spillover-caps", "0", "10", "18",
                 "--export-scenarios", str(report)]) == 0
    description = "'Waste Stream' = 'PLATE_WASTE' and 'Meal Period' = 'DINNER'"
    assert f"Long CSV filter: {description}" in capsys.readouterr().out
    with report.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert all(row["Long CSV filter"] == description and row["Input file"] == source.name for row in rows)
    assert [(row["Lowest gap"], row["Highest gap"], row["Includes zero"]) for row in rows] == [
        ("-9.0", "-9.0", "No"), ("-9.0", "-4.0", "No"), ("-9.0", "0.0", "Yes"),
    ]


def test_repeated_long_filters_prioritize_exact_headers_and_skip_unselected_values(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    source = tmp_path / "selected.csv"
    source.write_bytes((
        "Hall,Week,Weight,Waste Stream,waste_stream,Meal Period\r\n"
        "Caf\u00e9 Hall,2026-01,100,PLATE,PREP,DINNER\r\n"
        "North,2026-01,100,PLATE,PREP,DINNER\r\n"
        "Caf\u00e9 Hall,2026-02,90,PLATE,PREP,DINNER\r\n"
        "North,2026-02,110,PLATE,PREP,DINNER\r\n"
        "Caf\u00e9 Hall,2026-02-30,not ready,PLATE,PREP,LUNCH\r\n"
        "North,2026-02,,PREP,PLATE,DINNER\r\n"
        "North,2026-02,,PLATE,PREP,\r\n"
    ).encode("utf-8-sig"))
    report = tmp_path / "dining.md"

    assert main([str(source), "--long", "Hall,Week,Weight", "--long-filter", "Waste Stream", "PLATE",
                 "--long-filter", "meal-period", "DINNER", "--treated", "Caf\u00e9 Hall",
                 "--fit-end", "2026-01", "--post", "2026-02", "--rise", "North",
                 "--units", "kg", "--spillover-caps", "0", "20", "--export-scenarios", str(report)]) == 0
    description = "'Waste Stream' = 'PLATE' and 'Meal Period' = 'DINNER'"
    assert f"Long CSV filter: {description}" in capsys.readouterr().out
    text = report.read_text(encoding="utf-8")
    assert f"- **Long CSV filter** {description}" in text
    assert "| 0.0 | -20.0 | -20.0 | No |" in text
    assert "| 20.0 | -20.0 | 0.0 | Yes |" in text


@pytest.mark.parametrize(("contents", "second_filter", "message"), [
    ("Hall,Week,Weight,Stream,Meal Period,meal_period\n", ["meal-period", "DINNER"],
     "--long-filter column 'meal-period' is ambiguous"),
    ("Hall,Week,Weight,Stream,Meal Period\n", ["stream", "PREP"],
     "column 4 ('Stream'): specify --long-filter only once for each column."),
    ("Hall,Week,Weight,Stream,Meal Period\nEast,2026-01,10,PREP\n", ["Meal Period", "DINNER"],
     "line 2, column 5 ('Meal Period'): missing filter field"),
    ("Hall,Week,Weight,Stream,Meal Period\nEast,2026-01,10,PLATE,LUNCH\n", ["Meal Period", "DINNER"],
     "no data rows match 'Stream' = 'PLATE' and 'Meal Period' = 'DINNER'"),
    ("Hall,Week,Weight,Stream,Meal Period\nEast,2026-01,10,PLATE,DINNER\n", ["Meal Period", "DINNER"],
     "the panel contains only unit 'East'"),
], ids=["ambiguous-alias", "same-column-twice", "short-record", "no-match", "one-record"])
def test_repeated_long_filters_reject_ambiguous_or_incomplete_inputs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], contents: str, second_filter: list[str], message: str,
) -> None:
    source = tmp_path / "filters.csv"
    report = tmp_path / "dining.csv"
    source.write_text(contents, encoding="utf-8")

    with pytest.raises(SystemExit) as error:
        main([str(source), "--long", "Hall,Week,Weight", "--long-filter", "Stream", "PLATE",
              "--long-filter", *second_filter, "--treated", "East", "--fit-end", "2026-01", "--post", "2026-02",
              "--units", "kg", "--spillover-caps", "0", "--export-scenarios", str(report)])
    assert error.value.code == 2
    assert message in capsys.readouterr().err
    assert not report.exists()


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
