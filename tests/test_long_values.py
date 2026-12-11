from pathlib import Path

import pytest

from scfrontier.cli import main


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
