"""Checks for the two-month calibration and common-cap comparison."""

import json
from datetime import date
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
    primary = study["scenarios"][study["meta"]["default_scenario"]]
    actual = next(row for row in primary["frontier"] if row["slack"] == study["meta"]["default_slack"])
    finite = [row["radius"] for row in placebo["rows"] if row["status"] == "finite"]
    assert len(finite) == placebo["finite_downward"] == 21
    assert sum(radius >= actual["radius"] - 1e-8 for radius in finite) == placebo["finite_downward_above_actual"] == 14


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


def test_equal_length_block_rule_is_frozen_before_backtest(study: dict) -> None:
    diagnostic = study["diagnostics"]["blocked_calibration"]
    assert diagnostic["train_months"] == 24
    assert diagnostic["gap_months"] == 1
    assert diagnostic["target_months"] == 2
    assert diagnostic["calibration_count"] == 8
    assert diagnostic["backtest_count"] == 6

    selected = [row for row in diagnostic["rows"] if row["anchor"] == diagnostic["selected_anchor"]]
    calibration = [row for row in selected if row["split"] == "calibration"]
    backtest = [row for row in selected if row["split"] == "backtest"]
    assert len(calibration) == 8 and len(backtest) == 6
    assert calibration[-1]["post_end"] == "2015-06"
    assert backtest[0]["post_start"] == "2015-07"
    assert backtest[-1]["post_end"] == "2016-06"
    for row in selected + [diagnostic["policy"]]:
        train_end = date.fromisoformat(f"{row['train_end']}-01")
        train_start = date.fromisoformat(f"{row['train_start']}-01")
        post_start = date.fromisoformat(f"{row['post_start']}-01")
        assert (train_end.year - train_start.year) * 12 + train_end.month - train_start.month == 23
        assert (post_start.year - train_end.year) * 12 + post_start.month - train_end.month == 2
    assert all(
        left["post_end"] < right["post_start"] for left, right in zip(selected, selected[1:])
    )

    assert diagnostic["selected_anchor"] == min(
        diagnostic["candidates"], key=lambda row: row["calibration_mae"]
    )["anchor"]
    assert diagnostic["error_budget"] == pytest.approx(max(abs(row["gap"]) for row in calibration))
    assert diagnostic["backtest_covered"] == sum(
        abs(row["gap"]) <= diagnostic["error_budget"] for row in backtest
    ) == 0


def test_common_shock_quantifier_comparison_is_union_and_intersection(study: dict) -> None:
    comparison = study["comparisons"]["weight_quantifiers"]
    assert comparison["tolerance"] == pytest.approx(2.02995602)
    assert sorted({row["victoria_shift"] for row in comparison["rows"]}) == pytest.approx([-0.955359685, 0])
    for row in comparison["rows"]:
        lo, hi, budget = row["gap_lower"], row["gap_upper"], row["budget"]
        assert (row["existential_lower"], row["existential_upper"]) == pytest.approx((lo - budget, hi + budget))
        assert (row["universal_required_lower"], row["universal_required_upper"]) == pytest.approx((hi - budget, lo + budget))
        assert row["existential_zero_budget"] == pytest.approx(max(lo, -hi, 0))
        assert row["universal_zero_budget"] == pytest.approx(max(abs(lo), abs(hi)))
        assert row["universal_feasible"] == (hi - budget <= lo + budget)
        assert not row["universal_zero"] or (row["universal_feasible"] and row["existential_zero"])
    threshold = next(row for row in comparison["rows"] if row["case"] == "no_spillover" and row["budget_case"] == "existential_zero_budget")
    assert threshold["existential_zero"] and threshold["universal_feasible"] and not threshold["universal_zero"]
