"""Checks for the two-month calibration and common-cap comparison."""

import json
from math import sqrt
from pathlib import Path
from statistics import median

import pytest


@pytest.fixture(scope="module")
def study() -> dict:
    path = Path(__file__).resolve().parents[1] / "validation" / "results.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_fixed_two_month_windows_recover_the_holdout_forecasts(study: dict) -> None:
    holdout = study["diagnostics"]["holdout"]
    errors = holdout["holdout_gaps"]
    expected = [(left + right) / 2 for left, right in zip(errors, errors[1:])]
    pair = holdout["two_month"]
    assert pair["count"] == len(pair["rows"]) == 11
    assert pair["rows"][0]["start"] == holdout["holdout_ends"][0]
    assert pair["rows"][-1]["end"] == holdout["holdout_ends"][1]
    assert [row["gap"] for row in pair["rows"]] == pytest.approx(expected)
    assert pair["median_absolute"] == pytest.approx(median(map(abs, expected)))
    assert pair["min"] == pytest.approx(1.232523959)
    assert pair["max"] == pytest.approx(4.489089819)
    assert pair["at_least_actual_gap"] == 10


def test_zero_spillover_bias_budget_is_distance_to_gap_interval(study: dict) -> None:
    scenario = study["scenarios"][study["meta"]["default_scenario"]]
    point = next(row for row in scenario["frontier"] if row["slack"] == study["meta"]["default_slack"])
    bias = study["diagnostics"]["counterfactual_error"]
    assert bias["zero_spillover_budget"] == pytest.approx(point["lower"])
    assert bias["rows"][0]["radius"] == pytest.approx(point["radius"])
    assert 0 < bias["rows"][1]["radius"] < bias["rows"][0]["radius"]
    for row in bias["rows"]:
        assert row["lower_no_spillover"] == pytest.approx(point["lower"] - row["budget"])
        assert row["upper_no_spillover"] == pytest.approx(point["upper"] + row["budget"])
        assert abs(row["counterfactual_residual"]) <= row["budget"] + 1e-8
        assert row["observed_gap"] + row["spillover_correction"] - row["counterfactual_residual"] == pytest.approx(0, abs=1e-8)
    assert all(row["radius"] == 0 for row in bias["rows"][2:])


def test_rolling_default_calibration_matches_the_28_forecasts(study: dict) -> None:
    placebo = study["diagnostics"]["placebos"]
    default = next(row for row in placebo["fit_slack_calibration"] if row["slack"] == study["meta"]["default_slack"])
    intervals = [(row["lower"], row["upper"]) for row in placebo["rows"]]
    assert len(intervals) == 28
    assert default["windows_bracketing_zero"] == sum(lo <= 0 <= hi for lo, hi in intervals) == 0
    assert default["median_residual_budget"] == pytest.approx(median(max(lo, -hi, 0) for lo, hi in intervals))
    assert default["median_interval_width"] == pytest.approx(median(hi - lo for lo, hi in intervals))


def test_common_cap_distinguishes_infeasible_fit_from_no_spillover_solution(study: dict) -> None:
    common = study["comparisons"]["common_fit_cap"]
    by_scenario = {row["scenario"]: row for row in common["rows"]}
    assert common["cap"] == pytest.approx(2.02995602)
    assert by_scenario["victoria_excluded"]["fit_error"] > common["cap"]
    assert by_scenario["victoria_excluded"]["status"] == "infeasible_fit"
    assert by_scenario["victoria_up"]["status"] == "wrong_direction"
    assert by_scenario["victoria_down"]["radius"] == pytest.approx(0.955359685)
    assert by_scenario["base_2007"]["status"] == "different_anchor"


def test_stress_results_distinguish_truth_admission_from_wrong_sign(study: dict) -> None:
    stress = study["stress_simulation"]
    designs = {row["scenario"]: row for row in stress["scenario_summary"]}
    rows = {(row["scenario"], row["method"]): row for row in stress["rows"]}
    replications = stress["repetitions_per_scenario"]
    assert len(rows) == len(designs) * 3
    for name in ("stable_positive", "stable_negative"):
        assert designs[name]["true_configuration_admitted"] == 1
        assert rows[name, "joint"]["coverage"] == 1
        assert rows[name, "joint"]["incorrect_sign"] == 0

    assert designs["combined_negative"]["true_configuration_admitted"] == 0
    joint = rows["combined_negative", "joint"]
    assert 0 < joint["coverage"] < 0.5 < joint["incorrect_sign"] < 1
    assert joint["mean_interval_width"] > rows["combined_negative", "weights_only"]["mean_interval_width"]
    rate = joint["incorrect_sign"]
    assert joint["incorrect_sign_mcse"] == pytest.approx(sqrt(rate * (1 - rate) / replications))
