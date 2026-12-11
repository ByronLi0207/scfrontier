import csv
import re
from fractions import Fraction
from pathlib import Path

import pytest

from scfrontier.cli import main


def _arguments(tmp_path: Path, panel: bytes) -> list[str]:
    path = tmp_path / "panel.csv"
    path.write_bytes(panel)
    return [str(path), "--treated", "East", "--fit-end", "02", "--post", "03"]


PANEL = (b"period,East,West,North,Nearby\n01,1100,1000,1150,1100\n"
         b"01a,1125,1095,1185,1125\n01b,1175,1135,1255,1175\n"
         b"02,1200,1200,1350,1200\n03,1550,1400,1500,1490\n")


def test_donor_filter_reads_spreadsheet_csv_and_ignores_other_columns(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    args = _arguments(
        tmp_path, b'\xef\xbb\xbf PERIOD , eAsT , West  , Notes , NORTH , Nearby , Source \r\n'
        b'01,"1,100","1,000",week 1,"1,150",unavailable\r\n\r\n'
        b'02,"1,200","1,200",week 2,"1,350",,agency\r\n'
        b'03,"1,550","1,400",week 3,"1,500",1490,agency\r\n',
    )
    assert main(args + ["--donors", " north , west , nearby ", "--exclude", " NEARBY "]) == 0
    report = capsys.readouterr()
    assert report.err == ""
    lines = report.out.splitlines()
    assert lines[0].startswith("Allowing spillover")
    assert lines[1] == "Donors: West, NORTH"
    assert any(line.startswith("Pre-period fit cap: 50") for line in lines)


@pytest.mark.parametrize("options", [["--exclude", "Nearby"], ["--fit-cap", "50"]])
def test_feasible_reports_include_fit_error_and_weights(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], options: list[str],
) -> None:
    assert main(_arguments(tmp_path, PANEL) + options) == 0
    out = capsys.readouterr().out
    assert "Best fit, largest pre-period error:" in out
    assert "Gap at one best fit (treated minus synthetic):" in out
    assert "\nWeights: " in out
    assert "rerun with --export-series series.csv" in out


def test_export_series_uses_selected_column_with_a_comma_in_its_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    args = _arguments(
        tmp_path, b'period,Source,East,"West, Outer",North\n01,manual,1100,1000,1150\n'
        b'02,manual,1200,1200,1350\n03,manual,1550,1400,1500\n',
    )
    output = tmp_path / "filtered.csv"
    assert main(args + ["--donors", '"west, outer",north', "--exclude", "north",
                        "--export-series", str(output)]) == 0
    donors = capsys.readouterr().out.splitlines()[1]
    assert donors.startswith("Donors: ") and "West, Outer" in donors and "North" not in donors
    with output.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    assert [(row["period"], row["phase"], float(row["synthetic"]), float(row["gap"])) for row in rows] == [
        ("01", "fit", 1000.0, 100.0), ("02", "fit", 1200.0, 0.0), ("03", "post", 1400.0, 150.0),
    ]


@pytest.mark.parametrize(("row", "advice"), [
    (b"03,1550,metadata,", "fill in"),
    (b"03,1550,metadata", "add"),
    (b'03,1550,metadata,"1,40"', "groups of three"),
    (b"03,1550,metadata,NaN", "finite"),
])
def test_selected_bad_cell_reports_original_csv_location(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: bytes, advice: str,
) -> None:
    args = _arguments(tmp_path, b"Period,East,Notes,West\r\n01,1100,,1000\r\n02,1200,,1200\r\n\r\n" + row)
    with pytest.raises(SystemExit) as error:
        main(args + ["--donors", "west"])
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert args[0] in message
    assert "line 5, column 4 ('West')" in message
    assert advice in message.lower()


@pytest.mark.parametrize(("options", "fragments"), [
    (["--donors", "Unknown"], ["--donors", "Unknown", "header"]),
    (["--exclude", "Unknown"], ["--exclude", "Unknown", "header"]),
    (["--donors", "East"], ["--donors", "East", "treated"]),
    (["--exclude", "East"], ["--exclude", "East", "treated"]),
    (["--donors", "West,", "--exclude", "North"], ["--donors", "empty"]),
    (["--donors", "West", "--exclude", "west"], ["donor", "--exclude"]),
    (["--exclude", "Nearby", "--decline", "Unknown"], ["Unknown", "header"]),
    (["--fit-cap", "-1"], ["--fit-cap", "positive"]),
    (["--fit-cap", "nan"], ["--fit-cap", "finite"]),
    (["--fit-cap", "50", "--slack", "0"], ["--fit-cap", "--slack"]),
])
def test_invalid_donor_or_cap_options_are_usage_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], options: list[str], fragments: list[str],
) -> None:
    with pytest.raises(SystemExit) as error:
        main(_arguments(tmp_path, PANEL) + options)
    assert error.value.code == 2
    capture = capsys.readouterr()
    assert capture.out == ""
    diagnostic = capture.err.split("scfrontier: error: ", 1)[1]
    assert "unrecognized arguments" not in diagnostic
    assert all(fragment in diagnostic for fragment in fragments)


def test_unknown_spillover_donor_lists_panel_column_names(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    args = _arguments(tmp_path, b"period,East,Harbor Link,Ridge Road\n01,900,800,1000\n"
                                b"02,940,820,1060\n03,990,1040,1080\n")
    with pytest.raises(SystemExit) as error:
        main(args + ["--rise", "Harbour Link"])
    assert error.value.code == 2
    diagnostic = capsys.readouterr().err.split("scfrontier: error: ", 1)[1]
    assert "donor 'Harbour Link' is not in the panel header" in diagnostic
    assert "Use an exact column name: 'Harbor Link', 'Ridge Road'." in diagnostic


def test_excluding_the_only_exposed_donor_keeps_others_unexposed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(_arguments(tmp_path, PANEL) + ["--decline", "Nearby", "--exclude", "nearby"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("No spillover in the allowed directions")
    assert lines[1] == "Donors: West, North"
    assert "Donors allowed to decline: none" in lines
    assert "Donors allowed to rise: none" in lines
    assert "Treated unit: East, 2 donors" in lines
    assert "Fit periods: 01 to 02 (4)" in lines
    assert "Post-period outcome: mean of 03" in lines
    assert "Values are in outcome units." in lines
    assert "Without spillover, the gap ranges from +116.667 to +116.667" in lines


def test_fixed_cap_gap_bounds_and_required_relaxation_match_hand_calculation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    args = _arguments(tmp_path, PANEL)

    # Without Nearby, let w be the West share. The gaps in 01 and 02 are
    # 150w - 50 and 150w - 150. Their maximum absolute value is at least 50
    # since they differ by 100, and is 50 at w = 2/3. The other gaps are
    # 90w - 60 and 120w - 80, both zero at w = 2/3.
    minimum_cap = Fraction(150 - 50, 2)
    fixed_cap = 40
    export = tmp_path / "series.csv"
    assert main(args + ["--fit-cap", str(fixed_cap)]) == 0
    assert "Donors: West, North, Nearby" in capsys.readouterr().out
    assert main(args + ["--exclude", "Nearby", "--fit-cap", str(fixed_cap),
                        "--export-series", str(export)]) == 1
    infeasible = capsys.readouterr()
    lines = infeasible.out.splitlines()
    assert lines[0].startswith("No ") and "fit cap" in lines[0].lower().replace("--fit-cap", "fit cap")
    assert str(fixed_cap) in lines[0]
    assert lines[1] == "Donors: West, North"
    increase, suggested_cap = map(float, re.findall(r"\b\d+(?:\.\d+)?\b", lines[2]))
    assert increase == pytest.approx(float(minimum_cap - fixed_cap))
    assert suggested_cap == pytest.approx(float(minimum_cap))
    assert infeasible.err == ""
    assert not export.exists()

    assert main(args + ["--exclude", "Nearby", "--fit-cap", str(minimum_cap)]) == 0
    assert capsys.readouterr().out.startswith("Allowing spillover")

    # At cap 65, the 01 and 02 constraints give 85/150 <= w <= 115/150,
    # which also satisfies the other pre-period constraints.
    # The post gap 50 + 100w is increasing and its minimum is the spillover
    # radius when every included donor can move in either direction.
    fit_cap = 65
    low = 50 + 100 * Fraction(150 - fit_cap, 150)
    high = 50 + 100 * Fraction(50 + fit_cap, 150)
    assert main(args + ["--exclude", "Nearby", "--fit-cap", str(fit_cap), "--details"]) == 0
    report = capsys.readouterr().out
    assert report.startswith(f"Allowing spillover of up to {float(low):.3f}")
    assert f"Best fit, largest pre-period error: {float(minimum_cap):.3f}" in report
    assert f"from {float(low):+.3f} to {float(high):+.3f}" in report
