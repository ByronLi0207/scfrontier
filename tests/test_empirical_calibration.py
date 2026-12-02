"""Checks for the two-month calibration and common-cap comparison."""

from datetime import date
import csv
import json
from math import ceil, sqrt
from pathlib import Path
from statistics import median

import numpy as np
import pytest

from scfrontier import SyntheticControl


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


def test_error_slices_hold_absolute_budgets_fixed(study: dict) -> None:
    meta = study["meta"]
    baseline = study["scenarios"][meta["default_scenario"]]["frontier"]
    diagnostic = study["diagnostics"]["counterfactual_error"]
    slices = diagnostic["slices"]
    assert [curve["budget"] for curve in slices] == pytest.approx([
        0, diagnostic["zero_spillover_budget"] / 2, diagnostic["zero_spillover_budget"],
    ])
    assert [curve["zero_slack"] for curve in slices] == sorted(
        [curve["zero_slack"] for curve in slices], reverse=True,
    )
    assert slices[-1]["zero_slack"] == pytest.approx(meta["default_slack"])
    for point, *plotted in zip(baseline, *(curve["frontier"] for curve in slices), strict=True):
        assert all(row["slack"] == point["slack"] for row in plotted)
        assert plotted[0]["radius"] == point["radius"]
        assert [row["radius"] for row in plotted] == sorted(
            [row["radius"] for row in plotted], reverse=True,
        )
        for row, curve in zip(plotted, slices, strict=True):
            distance = max(0, point["lower"], -point["upper"])
            assert (row["status"] == "zero") == (distance <= curve["budget"])
    at_default = [next(row for row in curve["frontier"] if row["slack"] == meta["default_slack"])
                  for curve in slices]
    assert [row["radius"] for row in at_default] == pytest.approx([row["radius"] for row in diagnostic["rows"][:3]])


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


def test_policy_window_exports_an_observed_gap_without_error_or_coverage(study: dict) -> None:
    diagnostic = study["diagnostics"]["blocked_calibration"]
    policy = diagnostic["policy"]
    assert {"gap", "absolute_error", "covered"}.isdisjoint(policy)
    assert policy["observed_gap"] == pytest.approx(1.76632764948)
    assert {row["split"] for row in diagnostic["rows"]} == {"calibration", "backtest"}
    validation = Path(__file__).resolve().parents[1] / "validation"
    with (validation / "policy_window.csv").open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        assert {"gap", "absolute_error", "covered"}.isdisjoint(reader.fieldnames)
        assert len(list(reader)) == 1
    with (validation / "blocked_calibration.csv").open(encoding="utf-8", newline="") as stream:
        assert {row["split"] for row in csv.DictReader(stream)} == {"calibration", "backtest"}


def test_monthly_policy_thresholds_hold_the_fit_cap_fixed(study: dict) -> None:
    primary = study["scenarios"][study["meta"]["default_scenario"]]
    diagnosis = study["diagnostics"]["monthly_policy_window"]
    rows = diagnosis["rows"]
    assert diagnosis["fit_end"] == study["meta"]["fit_end"]
    assert diagnosis["slack"] == study["meta"]["default_slack"]
    assert [row["month"] for row in rows] == study["meta"]["post_months"]
    assert all(row["tolerance"] == pytest.approx(primary["fit_error"] + diagnosis["slack"]) for row in rows)
    assert [row["radius"] for row in rows] == pytest.approx([1.042, 0.869], abs=5e-4)
    assert sum(row["observed_gap"] for row in rows) / len(rows) == pytest.approx(primary["fit_gap"])
    assert all(abs(row["adjusted_gap"]) < 1e-8 for row in rows)


def test_spatial_budgets_use_only_early_blocks_and_exclude_the_target_city(study: dict) -> None:
    spatial = study["diagnostics"]["spatial_calibration"]
    treated = study["meta"]["treated"]
    assert spatial["market_count"] == len(study["meta"]["donors"]) == 20
    assert spatial["backtest_count"] == 120
    markets = {item["market"]: item for item in spatial["markets"]}
    assert markets.keys() == {treated, *study["meta"]["donors"]}
    for city, summary in markets.items():
        calibration = [row for row in spatial["rows"] if row["market"] == city and row["split"] == "calibration"]
        backtest = [row for row in spatial["rows"] if row["market"] == city and row["split"] == "backtest"]
        assert len(calibration) == 8 and len(backtest) == 6
        assert calibration[-1]["post_end"] < backtest[0]["post_start"]
        assert backtest[-1]["post_end"] == study["meta"]["fit_end"]
        assert summary["donor_count"] == len(study["meta"]["donors"])
        assert summary["own_budget"] == pytest.approx(max(row["absolute_error"] for row in calibration))
        expected = max(peer["own_budget"] for name, peer in markets.items() if name != city)
        assert summary["leave_city_out_budget"] == pytest.approx(expected)
        assert summary["own_budget_covered"] == sum(row["absolute_error"] <= summary["own_budget"] for row in backtest)
        assert summary["leave_city_out_covered"] == sum(row["absolute_error"] <= expected for row in backtest)
    assert spatial["own_budget_covered"] == sum(row["own_budget_covered"] for city, row in markets.items() if city != treated)
    assert spatial["leave_city_out_covered"] == sum(row["leave_city_out_covered"] for city, row in markets.items() if city != treated)


def test_other_market_maximum_depends_on_calgary(study: dict) -> None:
    spatial = study["diagnostics"]["spatial_calibration"]
    focal = study["meta"]["treated"]
    markets = {row["market"]: row for row in spatial["markets"]}
    dominant = max(markets, key=lambda city: markets[city]["own_budget"])
    assert spatial["dominant_budget_market"] == dominant == "Calgary"
    assert spatial["dominant_budget_peer_count"] == sum(
        row["leave_city_out_source"] == dominant for city, row in markets.items() if city != focal
    ) == 19
    assert spatial["leave_city_out_covered"] == 118
    for city, summary in markets.items():
        budget = max(row["own_budget"] for name, row in markets.items() if name not in {city, dominant})
        assert summary["leave_city_out_excluding_dominant_budget"] == pytest.approx(budget)
        covered = sum(row["absolute_error"] <= budget for row in spatial["rows"]
                      if row["market"] == city and row["split"] == "backtest")
        assert summary["leave_city_out_excluding_dominant_covered"] == covered
    assert spatial["leave_city_out_excluding_dominant_covered"] == sum(
        row["leave_city_out_excluding_dominant_covered"] for city, row in markets.items() if city != focal
    ) == 111
    assert spatial["vancouver_leave_city_out_excluding_dominant_covered"] == 4


def test_fixed_anchor_rule_freezes_other_city_thresholds_before_late_windows(study: dict) -> None:
    spatial = study["diagnostics"]["spatial_calibration"]
    frozen = spatial["fixed_anchor_p90"]
    focal = study["meta"]["treated"]
    assert frozen["anchor"] == "2012-01"
    assert frozen["percentile"] == 90
    assert {row["anchor"] for row in frozen["rows"]} == {frozen["anchor"]}
    assert {row["split"] for row in frozen["rows"]} == {"backtest"}
    cities = {focal, *study["meta"]["donors"]}
    late = {}
    for summary in spatial["markets"]:
        city = summary["market"]
        references = [row for row in frozen["references"] if row["market"] == city]
        late[city] = [row for row in frozen["rows"] if row["market"] == city]
        assert len(references) == len(cities) - 1
        assert {row["reference_market"] for row in references} == cities - {city}
        assert len(late[city]) == 6
        assert all(row["post_start"] >= "2015-07" for row in late[city])
        assert all(row["anchor"] == frozen["anchor"] and row["donor_count"] == len(cities) - 2
                   and row["calibration_count"] == 8 and row["calibration_end"] == "2015-06"
                   and row["calibration_start"] <= row["maximum_post_start"] <= row["maximum_post_end"]
                   <= row["calibration_end"] for row in references)
        candidates = sorted(row["maximum_absolute_error"] for row in references)
        expected = candidates[ceil(len(candidates) * frozen["percentile"] / 100) - 1]
        assert summary["fixed_anchor_p90_budget"] == pytest.approx(expected)
        assert all(row["budget"] == pytest.approx(expected) for row in late[city])
        assert all(row["covered"] == (row["absolute_error"] <= expected) for row in late[city])
        assert summary["fixed_anchor_p90_covered"] == sum(row["covered"] for row in late[city])
    assert frozen["covered"] == sum(row["covered"] for city, rows in late.items() if city != focal for row in rows) == 107
    assert frozen["count"] == sum(len(rows) for city, rows in late.items() if city != focal) == 120
    assert frozen["vancouver_covered"] == sum(row["covered"] for row in late[focal]) == 5
    assert frozen["vancouver_count"] == len(late[focal]) == 6
    assert frozen["vancouver_budget"] == pytest.approx(2.213929777)


def test_fixed_anchor_reference_refits_without_held_out_city_as_donor(study: dict) -> None:
    spatial = study["diagnostics"]["spatial_calibration"]["fixed_anchor_p90"]
    evidence = next(row for row in spatial["references"]
                    if row["market"] == "Vancouver" and row["reference_market"] == "Charlottetown")
    path = Path(__file__).resolve().parents[1] / "data" / "panel.csv"
    with path.open(encoding="utf-8", newline="") as stream:
        names, *rows = csv.reader(stream)
    cities = names[1:]
    months = [row[0] for row in rows]
    values = np.array([row[1:] for row in rows], dtype=float)
    outcomes = 100 * np.log(values / values[months.index(spatial["anchor"])])
    target = cities.index("Charlottetown")
    starts = range(months.index("2014-03"), months.index("2015-07"), 2)

    def maximum(excluded: set[str]) -> tuple[float, int]:
        donors = [i for i, name in enumerate(cities) if name not in excluded]
        gaps = []
        for start in starts:
            pre = outcomes[start - 25:start - 1]
            post = outcomes[start:start + 2].mean(axis=0)
            model = SyntheticControl(pre[:, target], pre[:, donors], post[target], post[donors])
            gaps.append((abs(model.gap(model.fit()[1])), start))
        return max(gaps)

    omitted, max_start = maximum({"Charlottetown", "Vancouver"})
    admitted, _ = maximum({"Charlottetown"})
    assert evidence["maximum_absolute_error"] == pytest.approx(omitted)
    assert evidence["maximum_post_start"] == months[max_start]
    assert omitted != pytest.approx(admitted)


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


def test_later_gaps_are_scored_over_all_admissible_weights(study: dict) -> None:
    spatial = study["diagnostics"]["spatial_calibration"]
    frozen = spatial["fixed_anchor_p90"]
    for row in frozen["rows"]:
        assert row["gap_lower"] <= row["gap"] <= row["gap_upper"]
        assert row["least_absolute_error"] <= row["absolute_error"] <= row["greatest_absolute_error"]
    # One best-fit weight vector per window sits between the two set-valued counts.
    assert (frozen["covered_all_weights"], frozen["covered"], frozen["covered_some_weights"]) == (98, 107, 109)
    assert (frozen["vancouver_covered_all_weights"], frozen["vancouver_covered_some_weights"]) == (3, 5)
    assert (spatial["leave_city_out_covered_all_weights"], spatial["leave_city_out_covered_some_weights"]) == (118, 120)


def test_time_separated_risk_coverage_uses_disjoint_windows(study: dict) -> None:
    stress = study["stress_simulation"]
    rows = stress["risk_coverage_disjoint_rows"]
    assert len(rows) == len(stress["risk_coverage_rows"])
    for row in rows:
        # Consecutive windows share a month, so one window separates the batches.
        assert row["calibration_windows"] + row["evaluation_windows"] + 1 == stress["pseudo_post_windows"]
    joint = next(row for row in rows if row["method"] == "joint"
                 and row["assumed_radius"] == 0.35 and row["target_coverage"] == 0.5)
    assert joint["evaluation_call_count"] == 2959 and joint["incorrect_sign_count"] == 752
