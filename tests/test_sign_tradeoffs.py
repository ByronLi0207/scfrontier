"""Tests for sign decisions, paired simulation errors, and the stress grid."""

import json
from math import sqrt
from pathlib import Path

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
