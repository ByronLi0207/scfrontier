"""Tests for sign decisions, paired simulation errors, and the stress grid."""

import json
from math import sqrt
from pathlib import Path

import numpy as np

import pytest

from scripts import simulate


def test_sign_tally_partitions_draws_and_reports_possible_zero_events():
    tally = simulate.sign_tally([1, 0, -1, 1], effect=0.10)
    assert (tally["correct_sign_count"], tally["incorrect_sign_count"], tally["abstain_count"]) == (2, 1, 1)
    assert tally["incorrect_sign_mcse"] == pytest.approx(sqrt(0.25 * 0.75 / 4))
    assert tally["incorrect_sign_upper_95_if_zero"] is None

    possible = simulate.sign_tally([0] * 400, effect=0.10)
    assert possible["correct_sign_upper_95_if_zero"] == pytest.approx(1 - 0.05 ** (1 / 400))
    structural = simulate.sign_tally([0] * 400, effect=0.10, wrong_sign_impossible=True)
    assert structural["incorrect_sign_structural_zero"]
    assert structural["incorrect_sign_upper_95_if_zero"] is None


def test_paired_mcse_uses_replicate_level_differences():
    comparison = simulate.paired_sign_changes([1, 0, 0, 0], [1, 1, -1, 0], effect=0.10)
    assert comparison["correct_sign_delta"] == -0.25
    assert comparison["incorrect_sign_delta"] == -0.25
    assert comparison["abstain_delta"] == 0.50
    assert comparison["correct_sign_paired_mcse"] == 0.25
    assert comparison["incorrect_sign_paired_mcse"] == 0.25
    assert comparison["abstain_paired_mcse"] == pytest.approx(sqrt(1 / 3) / 2)


def test_stress_grid_matches_paired_scenarios_and_method_nesting():
    result_path = Path(__file__).resolve().parents[1] / "validation" / "results.json"
    stress = json.loads(result_path.read_text(encoding="utf-8"))["stress_simulation"]
    rows = {(row["scenario"], row["method"]): row for row in stress["rows"]}
    stable = rows[("stable_positive", "joint")]
    assert (stable["correct_sign_count"], stable["incorrect_sign_count"], stable["abstain_count"]) == (0, 0, 400)
    assert rows[("stable_positive", "spillover_only")]["correct_sign_count"] == 279
    assert rows[("combined_negative", "joint")]["incorrect_sign_count"] == 353
    assert len(stress["paired_rows"]) == 14

    grid = {(row["true_effect"], row["drift_share"], row["assumed_radius"], row["method"]): row
            for row in stress["grid_rows"]}
    assert len(grid) == 4 * 3 * 3 * 3
    assert grid[(0.10, 0.0, 0.35, "spillover_only")]["correct_sign_count"] == 279
    for (effect, drift, radius, method), row in grid.items():
        assert row["correct_sign_count"] + row["incorrect_sign_count"] + row["abstain_count"] == row["repetitions"]
        joint = grid[(effect, drift, radius, "joint")]
        assert joint["correct_sign_count"] <= row["correct_sign_count"]
        assert joint["incorrect_sign_count"] <= row["incorrect_sign_count"]
        assert joint["abstain_count"] >= row["abstain_count"]


def test_matched_calls_keep_the_strongest_signful_cases_and_preserve_trial_order():
    signs = np.array([[1, -1, 1, 0], [0, 1, -1, 1], [1, 0, 0, -1]])
    margins = np.array([[0.9, 0.5, 0.8, -0.1], [-0.2, 0.4, 0.6, 0.4], [0.3, -0.4, -0.4, 0.1]])
    matched = simulate.match_calls(signs, margins)
    assert matched.tolist() == [[1, 0, 1, 0], [0, 1, -1, 0], [1, 0, 0, -1]]
    assert np.count_nonzero(matched, axis=1).tolist() == [2, 2, 2]
    signs[2] = 0
    assert not simulate.match_calls(signs, margins).any()


def test_matched_abstention_estimates_recompute_ranks_and_quota_in_paired_bootstrap():
    signs = np.array([[1, 1, -1, 0], [0, 1, -1, 1], [1, 0, 0, -1]])
    margins = np.array([[0.9, 0.5, 0.8, -0.1], [-0.2, 0.4, 0.6, 0.4], [0.3, -0.4, -0.4, 0.1]])
    indices = np.array([[0, 1, 1, 3], [1, 1, 2, 2], [0, 1, 2, 3]])
    rows = simulate.matched_abstention(signs, margins, 0.1, indices)
    assert all(row["call_count"] == 2 and row["abstain_count"] == 2 for row in rows)
    assert rows[0]["wrong_given_call"] == 0.5
    assert rows[0]["correct_sign_delta"] == 0
    assert rows[1]["correct_sign_joint_only_count"] == 1
    assert rows[1]["correct_sign_method_only_count"] == 1
    # The shared draws change the common quota (2, 0, 2); the joint-minus-
    # weights correct-call differences over all four observations are -.25, 0, 0.
    assert rows[0]["correct_sign_paired_bootstrap_se"] == pytest.approx(sqrt(1 / 48))


def test_risk_coverage_freezes_threshold_and_accounts_for_paired_designs():
    calibration = np.tile([[.10, 1], [.20, 1], [.30, 1], [.40, 1]], (2, 3, 1, 1))
    evaluation = np.tile([[.15, .50], [-.70, -.30], [.90, .95], [-1.30, -1.10]], (2, 3, 1, 1))
    effects = np.array([.1, .5])
    row = next(row for row in simulate.risk_coverage(calibration, evaluation, effects)
               if row["target_coverage"] == .50 and row["method"] == "joint")
    assert row["calibration_threshold"] == .30
    assert row["calibration_coverage"] == .50
    assert row["evaluation_coverage"] == .75
    assert row["evaluation_call_count"] == 6
    assert row["incorrect_sign_count"] == 4
    assert row["wrong_given_call"] == pytest.approx(2 / 3)
    assert row["evaluation_coverage_mcse"] == pytest.approx(.25)
    assert row["wrong_given_call_mcse"] == pytest.approx(sqrt(2 / 9) / 1.5)

    abstention = next(row for row in simulate.risk_coverage(calibration, evaluation / 10, -effects)
                      if row["target_coverage"] == .50 and row["method"] == "joint")
    assert abstention["calibration_threshold"] == .30
    assert abstention["calibration_coverage"] == .50
    assert abstention["evaluation_coverage"] == 0
    assert abstention["wrong_given_call"] is None
    assert abstention["wrong_given_call_mcse"] is None


def test_crossed_grid_keeps_all_drift_targets_and_matches_legacy_slice():
    path = Path(__file__).resolve().parents[1] / "validation" / "results.json"
    stress = json.loads(path.read_text(encoding="utf-8"))["stress_simulation"]
    fields = ("true_effect", "drift_share", "assumed_radius", "method")
    crossed = {tuple(row[field] for field in fields) + (row["drift_target"],): row
               for row in stress["crossed_grid_rows"]}
    assert len(crossed) == 4 * (1 + 2 * 3) * 3 * 3
    for old in stress["grid_rows"]:
        target = None if old["drift_share"] == 0 else (
            "Victoria" if old["true_effect"] > 0 else "Toronto and Oshawa"
        )
        published = crossed[tuple(old[field] for field in fields) + (target,)]
        for key, value in old.items():
            assert value == published[key]

    matched = {(row["true_effect"], row["drift_share"], row["assumed_radius"], row["method"], row["drift_target"]): row
               for row in stress["matched_abstention_rows"]}
    assert matched.keys() == crossed.keys()
    for (effect, drift, radius, method, target), row in matched.items():
        common = min(
            crossed[(effect, drift, radius, arm, target)]["repetitions"]
            - crossed[(effect, drift, radius, arm, target)]["abstain_count"]
            for arm in simulate.METHODS
        )
        assert row["call_count"] == row["correct_sign_count"] + row["incorrect_sign_count"] == common
        assert row["abstain_count"] == row["repetitions"] - common
        if common == 0:
            assert row["wrong_given_call"] is None


def test_held_out_curve_reaches_the_raw_call_ceiling_at_each_budget():
    path = Path(__file__).resolve().parents[1] / "validation" / "results.json"
    stress = json.loads(path.read_text(encoding="utf-8"))["stress_simulation"]
    assert stress["risk_coverage_calibration_seed"] != stress["risk_coverage_evaluation_seed"] == stress["seed"]
    rows = stress["risk_coverage_rows"]
    assert len(rows) == len(simulate.STRESS_GRID_BUDGETS) * len(simulate.STRESS_COVERAGE_TARGETS) * len(simulate.METHODS)
    for budget in simulate.STRESS_GRID_BUDGETS:
        for method in simulate.METHODS:
            curve = [row for row in rows if row["assumed_radius"] == budget and row["method"] == method]
            assert tuple(row["target_coverage"] for row in curve) == simulate.STRESS_COVERAGE_TARGETS
            coverage = [row["evaluation_coverage"] for row in curve]
            assert coverage == sorted(coverage)
            thresholds = [row["calibration_threshold"] for row in curve]
            assert thresholds == sorted(thresholds, reverse=True)
            raw = [row for row in stress["crossed_grid_rows"]
                   if row["assumed_radius"] == budget and row["method"] == method]
            ceiling = curve[-1]
            assert ceiling["calibration_threshold"] == 0
            assert ceiling["designs"] == len(raw)
            wrong = sum(row["incorrect_sign_count"] for row in raw)
            calls = wrong + sum(row["correct_sign_count"] for row in raw)
            assert ceiling["evaluation_call_count"] == calls
            assert ceiling["incorrect_sign_count"] == wrong
            assert ceiling["wrong_given_call"] == pytest.approx(wrong / calls)
