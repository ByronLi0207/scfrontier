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
    assert "Gap at the best fit (treated minus synthetic): +1.766" in out
    assert "the gap ranges from +0.733 to +2.040" in out
    assert "Smallest spillover that brings the gap to zero: 0.955" in out
    assert "Victoria -0.955" in out


def test_enough_slack_needs_no_spillover(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(STUDY + ["--slack", "0.6"]) == 0
    assert "no spillover is needed" in capsys.readouterr().out


def test_wrong_direction_is_reported(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(STUDY + ["--rise", "Victoria"]) == 0
    assert "No spillover in the allowed directions" in capsys.readouterr().out


def test_unknown_unit_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main([str(PANEL), "--treated", "Nowhere", "--fit-end", "2016-06", "--post", "2016-08"])
    assert "is not in the panel" in capsys.readouterr().err


def test_panel_reader_rejects_gaps(tmp_path: Path) -> None:
    path = tmp_path / "panel.csv"
    path.write_text("period,a,b\n1,1.0,2.0\n2,,3.0\n", encoding="utf-8")
    with pytest.raises(ValueError):
        read_panel(path)
