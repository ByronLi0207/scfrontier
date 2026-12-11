from pathlib import Path

import pytest

from scfrontier.cli import main


@pytest.mark.parametrize(("treated_post", "comparison"), [(1100, "below"), (1000, "above"), (1050, "about the same as")])
def test_verdict_compares_with_donor_changes_in_the_needed_direction(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], treated_post: int, comparison: str,
) -> None:
    panel = tmp_path / "bridge.csv"
    panel.write_text(
        "month,Harbor,Pattullo,South,North\n"
        "2025-01,1000,1000,3000,2000\n"
        "2025-02,1100,1100,3100,2100\n"
        f"2025-03,{treated_post},1250,1500,3700\n"
        f"2025-04,{treated_post},1350,1600,3800\n",
        encoding="utf-8",
    )

    assert main([str(panel), "--treated", "Harbor", "--fit-end", "2025-02", "--post",
                 "2025-03", "2025-04", "--rise", "Pattullo", "South", "--units", "trips/day"]) == 0
    assert (
        f"The spillover needed to erase the gap is {comparison} the largest observed rise (250.000 trips/day) "
        "among donors allowed to rise, based on fit- and post-period averages."
    ) in capsys.readouterr().out.splitlines()


def test_long_verdict_rounds_measured_change_without_inflating_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    panel = tmp_path / "flow.csv"
    panel.write_text(
        "station,sample_day,mass\n"
        "Upstream,2025-07,1.4\n"
        "Bypass,2025-07,1.4\n"
        "Upstream,2025-08,1.4375\n"
        "Bypass,2025-08,1.5\n",
        encoding="utf-8",
    )

    assert main([str(panel), "--long", "station,sample_day,mass", "--treated", "Upstream",
                 "--fit-end", "2025-07", "--post", "2025-08", "--rise", "Bypass", "--units", "kg/s"]) == 0
    output = capsys.readouterr().out
    assert "Allowing spillover of up to 0.063 kg/s per donor" in output
    assert "below the largest observed rise (0.100 kg/s)" in output
