"""Evaluate effect-set inclusion and false sign declarations under known spillovers."""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt
from typing import Any

import numpy as np
from numpy.typing import NDArray

from scfrontier import SyntheticControl

SEED = 20261202
REPETITIONS = 400
RADIUS = 0.35
FIT_SLACK = 0.15
TOLERANCE = 1e-8
METHODS = ("weights_only", "spillover_only", "joint")


@dataclass(frozen=True)
class Design:
    name: str
    effect: float
    spillover_min: tuple[float, float, float]
    spillover_max: tuple[float, float, float]
    down: tuple[int, int, int]
    up: tuple[int, int, int]


DESIGNS = (
    Design("sparse_null", 0, (-0.325, 0, 0), (-0.275, 0, 0), (1, 0, 0), (0, 0, 0)),
    Design("broad_null", 0, (-0.34, -0.34, -0.34), (-0.10, -0.10, -0.10), (1, 1, 1), (0, 0, 0)),
    Design("mixed_null", 0, (-0.34, 0.12, 0.08), (-0.21, 0.32, 0.31), (1, 0, 0), (0, 1, 1)),
    Design("misspecified_null", 0, (-0.325, 0, 0), (-0.275, 0, 0), (0, 1, 0), (0, 0, 0)),
    Design("sparse_positive", 0.20, (-0.325, 0, 0), (-0.275, 0, 0), (1, 0, 0), (0, 0, 0)),
    Design("clean_positive", 0.35, (0, 0, 0), (0, 0, 0), (1, 0, 0), (0, 0, 0)),
)


def rate(indicators: list[bool]) -> tuple[float, float]:
    probability = sum(indicators) / len(indicators)
    return probability, sqrt(probability * (1 - probability) / len(indicators))


def sign(interval: tuple[float, float]) -> int:
    lower, upper = interval
    if lower > TOLERANCE:
        return 1
    if upper < -TOLERANCE:
        return -1
    return 0


def simulate() -> dict[str, Any]:
    """Run repeated trials, sharing draws across all three methods within a trial."""
    rng = np.random.default_rng(SEED)
    fit_center = np.array([0.55, 0.25, 0.20])
    selectors = np.tile(np.eye(3)[:2], (3, 1))
    outcomes = []
    summaries = []
    for design in DESIGNS:
        down, up = np.array(design.down), np.array(design.up)
        method_runs: dict[str, list[tuple[float, float]]] = {method: [] for method in METHODS}
        biases: list[float] = []
        joint_only: list[bool] = []
        same_decision: list[bool] = []
        truth_admitted: list[bool] = []
        for _ in range(REPETITIONS):
            shared = rng.normal(0, 0.2, len(selectors))
            donor_pre = selectors + shared[:, None]
            noise = rng.uniform(0.01, 0.04)
            treated_pre = np.einsum("ij,j->i", donor_pre, fit_center) + noise * np.array([1, 1, -1, -1, 0, 0])
            first, second = rng.uniform([0.40, 0.24], [0.43, 0.26])
            true_weights = np.array([first, second, 1 - first - second])
            donor_post = np.array([0, 0.60, 1]) + rng.uniform(-0.02, 0.02, 3)
            spillover = rng.uniform(design.spillover_min, design.spillover_max)
            treated_post = float((donor_post - spillover) @ true_weights + design.effect)

            model = SyntheticControl(treated_pre, donor_pre, treated_post, donor_post)
            fit_error, weights = model.fit()
            np.testing.assert_allclose(fit_error, noise, atol=TOLERANCE)
            np.testing.assert_allclose(weights, fit_center, atol=TOLERANCE)
            fit_limit = fit_error + FIT_SLACK
            gap = float(treated_post - donor_post @ weights)
            intervals = {
                "weights_only": model.gap_range(fit_limit),
                "spillover_only": (gap - RADIUS * float(down @ weights), gap + RADIUS * float(up @ weights)),
                "joint": model.gap_range(fit_limit, RADIUS, down, up),
            }
            true_fit_error = np.max(np.abs(treated_pre - np.einsum("ij,j->i", donor_pre, true_weights)))
            admitted = bool(
                true_fit_error <= fit_limit + TOLERANCE
                and np.all(spillover >= -RADIUS * down - TOLERANCE)
                and np.all(spillover <= RADIUS * up + TOLERANCE)
            )
            lower, upper = intervals["joint"]
            if admitted and not lower - TOLERANCE <= design.effect <= upper + TOLERANCE:
                raise AssertionError(f"Joint range omits an admissible truth in {design.name}")
            for method, interval in intervals.items():
                method_runs[method].append(interval)
            decisions = {method: sign(interval) for method, interval in intervals.items()}
            joint_only.append(bool(decisions["weights_only"] and decisions["spillover_only"] and not decisions["joint"]))
            same_decision.append(len(set(decisions.values())) == 1)
            truth_admitted.append(admitted)
            biases.append(gap - design.effect)

        for method, intervals in method_runs.items():
            estimates = [sign(interval) for interval in intervals]
            coverage, coverage_mcse = rate([lo - TOLERANCE <= design.effect <= hi + TOLERANCE for lo, hi in intervals])
            zero_excluded, zero_excluded_mcse = rate([estimate != 0 for estimate in estimates])
            incorrect_sign, incorrect_sign_mcse = rate([estimate != 0 and estimate != np.sign(design.effect) for estimate in estimates])
            outcomes.append({
                "scenario": design.name,
                "method": method,
                "true_effect": design.effect,
                "coverage": coverage,
                "coverage_mcse": coverage_mcse,
                "zero_excluded": zero_excluded,
                "zero_excluded_mcse": zero_excluded_mcse,
                "incorrect_sign": incorrect_sign,
                "incorrect_sign_mcse": incorrect_sign_mcse,
                "mean_interval_width": float(np.mean([hi - lo for lo, hi in intervals])),
            })

        joint_only_rate, joint_only_mcse = rate(joint_only)
        same_rate, same_mcse = rate(same_decision)
        admitted_rate, admitted_mcse = rate(truth_admitted)
        summaries.append({
            "scenario": design.name,
            "true_effect": design.effect,
            "true_spillover_min": design.spillover_min,
            "true_spillover_max": design.spillover_max,
            "assumed_down_exposure": design.down,
            "assumed_up_exposure": design.up,
            "true_configuration_admitted": admitted_rate,
            "true_configuration_admitted_mcse": admitted_mcse,
            "joint_only_erasure": joint_only_rate,
            "joint_only_erasure_mcse": joint_only_mcse,
            "methods_agree": same_rate,
            "methods_agree_mcse": same_mcse,
            "unadjusted_fit_bias": float(np.mean(biases)),
            "unadjusted_fit_bias_mcse": float(np.std(biases, ddof=1) / sqrt(REPETITIONS)),
        })

    return {
        "seed": SEED,
        "repetitions_per_scenario": REPETITIONS,
        "radius": RADIUS,
        "fit_slack": FIT_SLACK,
        "rows": outcomes,
        "scenario_summary": summaries,
    }
