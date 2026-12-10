from pathlib import Path

import pytest

from scfrontier.cli import main, read_panel

PANEL = Path(__file__).resolve().parent.parent / "data" / "panel.csv"
STUDY = [str(PANEL), "--treated", "Vancouver", "--fit-end", "2016-06",
         "--post", "2016-08", "2016-09", "--log-index", "2012-01"]


def test_study_numbers_from_the_command_line(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(STUDY + ["--slack", "0.1", "--decline", "Victoria"]) == 0
    out = capsys.readouterr().out
    assert "Best fit, largest pre-period error: 1.930" in out
    assert "Gap at one best fit (treated minus synthetic): +1.766" in out
    assert "the gap ranges from +0.733 to +2.040" in out
    assert out.splitlines()[0] == "Allowing spillover of up to 0.956 log points per donor makes a zero gap possible."
    assert "predicts the untreated outcome without error" in out
    assert "rerun with --export-series series.csv and open series.csv" in out
    assert "Victoria -0.955" in out


def test_enough_slack_needs_no_spillover(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(STUDY + ["--slack", "0.6"]) == 0
    assert "A gap of zero is possible within the allowed fit error, without spillover." in capsys.readouterr().out


def test_wrong_direction_is_reported(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(STUDY + ["--rise", "Victoria"]) == 0
    assert "No spillover in the allowed directions" in capsys.readouterr().out


@pytest.mark.parametrize(("option", "treated_post"), [("--decline", 150), ("--rise", 90)])
def test_repeated_direction_options_keep_all_donors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], option: str, treated_post: int,
) -> None:
    path = tmp_path / "panel.csv"
    path.write_text(
        f"period,Harbor,South,North\n01,100,100,120\n02,{treated_post},120,120\n",
        encoding="utf-8",
    )
    args = [str(path), "--treated", "Harbor", "--fit-end", "01", "--post", "02"]
    assert main(args + [option, "South", "North"]) == 0
    grouped = capsys.readouterr().out
    assert grouped.startswith("Allowing spillover of up to 30.000 outcome units per donor")
    assert main(args + [option, "South", option, "North"]) == 0
    assert capsys.readouterr().out == grouped


def test_unknown_unit_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main([str(PANEL), "--treated", "Nowhere", "--fit-end", "2016-06", "--post", "2016-08"])
    assert "is not in the panel" in capsys.readouterr().err


def test_panel_reader_rejects_gaps(tmp_path: Path) -> None:
    path = tmp_path / "panel.csv"
    path.write_text("period,a,b\n1,1.0,2.0\n2,,3.0\n", encoding="utf-8")
    with pytest.raises(ValueError):
        read_panel(path)


def test_panel_reader_accepts_spreadsheet_csv(tmp_path: Path) -> None:
    path = tmp_path / "panel.csv"
    path.write_bytes(
        b'\xef\xbb\xbfPERIOD,North,South\r\n'
        b'01,"1,250.5","-1,200"\r\n\r\n02,1300,1400\r\n'
    )
    row_lines: list[int] = []
    periods, units, values = read_panel(path, row_lines=row_lines)
    assert periods == ["01", "02"]
    assert units == ["North", "South"]
    assert values.tolist() == [[1250.5, -1200.0], [1300.0, 1400.0]]
    assert row_lines == [2, 4]


@pytest.mark.parametrize(
    ("row", "column", "unit", "advice"),
    [("02,30", 3, "South", "Add the missing observation"),
     ("02,30,", 3, "South", "Fill in the missing observation"),
     ("02,30,no data", 3, "South", "Remove metadata columns"),
     ('02,"12,34",30', 2, "North", "Remove commas or use groups of three digits"),
     ("02,1,200,30", 4, None, "Remove extra fields or quote numbers that contain commas")],
)
def test_panel_reader_locates_invalid_cells(
    tmp_path: Path, row: str, column: int, unit: str | None, advice: str,
) -> None:
    path = tmp_path / "panel.csv"
    path.write_text(f"period,North,South\n01,10,20\n\n{row}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=rf"line 4, column {column}\b") as error:
        read_panel(path)
    assert advice in str(error.value)
    if unit is not None:
        assert unit in str(error.value)


@pytest.mark.parametrize(
    ("header", "treated", "donor", "expected_treated", "expected_donor"),
    [("Target,Main Donor,West", "tARGET", "main donor", "Target", "Main Donor"),
     (" Target ,Park\u00a0and Ride,West", " TARGET ", "park and ride", "Target", "Park\u00a0and Ride"),
     ("Target,Main  Donor,Main Donor", "Target", "Main  Donor", "Target", "Main  Donor"),
     ("Target,Main  Donor,Main Donor", "Target", "main  donor", "Target", "Main  Donor"),
     ("Unit,UNIT,West", "Unit", "UNIT", "Unit", "UNIT")],
)
def test_cli_matches_unit_names_with_exact_match_taking_precedence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], header: str, treated: str,
    donor: str, expected_treated: str, expected_donor: str,
) -> None:
    path = tmp_path / "panel.csv"
    path.write_text(f"period,{header}\n01,100,100,120\n02,150,120,130\n", encoding="utf-8")
    assert main([str(path), "--treated", treated, "--fit-end", "01", "--post", "02",
                 "--decline", donor]) == 0
    out = capsys.readouterr().out
    assert f"Treated unit: {expected_treated}, 2 donors" in out
    assert f"Donor shifts at the threshold (approximate): {expected_donor} -30.000" in out


@pytest.mark.parametrize("first,second,query", [("Unit", "UNIT", "unit"), ("East Line", "East  Line", " east line ")])
def test_cli_rejects_ambiguous_unit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], first: str, second: str, query: str,
) -> None:
    path = tmp_path / "panel.csv"
    path.write_text(f"period,{first},{second},West\n01,100,100,120\n02,150,120,130\n", encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main([str(path), "--treated", query, "--fit-end", "01", "--post", "02"])
    assert error.value.code == 2
    diagnostic = capsys.readouterr().err
    assert "ambiguous" in diagnostic
    assert repr(first) in diagnostic and repr(second) in diagnostic
