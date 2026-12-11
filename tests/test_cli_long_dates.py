from pathlib import Path

import pytest

from scfrontier.cli import main


def test_long_panel_validates_calendar_dates_among_milestones(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    panel = tmp_path / "impossible-date.csv"
    panel.write_text(
        "Site,Reading Date,Hourly Count\n"
        "Test,Before opening,100\nControl,Before opening,100\n"
        "Test,2026-02-30,90\nControl,2026-02-30,110\n",
        encoding="utf-8",
    )

    with pytest.raises(SystemExit) as error:
        main([str(panel), "--long", "Site,Reading Date,Hourly Count", "--treated", "Test",
              "--fit-end", "Before opening", "--post", "2026-02-30", "--rise", "Control"])
    assert error.value.code == 2
    diagnostic = capsys.readouterr().err
    assert "line 4, column 2 ('Reading Date'): invalid date '2026-02-30'." in diagnostic
    assert "Use a valid calendar date." in diagnostic


def test_long_panel_rejects_duplicate_date_spellings_among_milestones(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    panel = tmp_path / "two-date-spellings.csv"
    panel.write_text(
        "Site,Reading Date,Hourly Count\n"
        "Test,Before opening,100\nControl,Before opening,100\n"
        "Test,2026-03-05,90\nControl,2026-03-05,110\n"
        "Test,3/5/2026,80\nControl,3/5/2026,120\n",
        encoding="utf-8",
    )

    with pytest.raises(SystemExit) as error:
        main([str(panel), "--long", "Site,Reading Date,Hourly Count", "--treated", "Test",
              "--fit-end", "Before opening", "--post", "2026-03-05", "3/5/2026", "--rise", "Control"])
    assert error.value.code == 2
    diagnostic = capsys.readouterr().err
    assert "line 6, column 2 ('Reading Date'): '3/5/2026' is the same date as '2026-03-05'." in diagnostic
    assert "Use one label for each date." in diagnostic
