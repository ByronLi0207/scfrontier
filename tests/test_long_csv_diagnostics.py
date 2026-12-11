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
