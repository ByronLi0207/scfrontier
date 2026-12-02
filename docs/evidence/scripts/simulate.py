"""Evaluate effect-set inclusion and false sign declarations under known spillovers."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import product
from math import ceil, expm1, log, sqrt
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


def decision_events(decisions: list[int], effect: float) -> dict[str, NDArray[np.bool_]]:
    """Assign each replicate to a correct sign, an incorrect sign, or abstention."""
    values = np.asarray(decisions)
    declared = values != 0
    matches = values == np.sign(effect)
    return {
        "correct_sign": declared & matches,
        "incorrect_sign": declared & ~matches,
        "abstain": ~declared,
    }


def sign_tally(
    decisions: list[int], effect: float, *, wrong_sign_impossible: bool = False,
) -> dict[str, int | float | bool | None]:
    """Report decision frequencies and distinguish sampled from structural zeros."""
    estimates: dict[str, int | float | bool | None] = {}
    n = len(decisions)
    for event, indicators in decision_events(decisions, effect).items():
        count = int(indicators.sum())
        probability = count / n
        structural_zero = event == "incorrect_sign" and wrong_sign_impossible
        if structural_zero and count:
            raise AssertionError("A structurally impossible sign event occurred")
        estimates[f"{event}_count"] = count
        estimates[event] = probability
        estimates[f"{event}_mcse"] = sqrt(probability * (1 - probability) / n)
        estimates[f"{event}_structural_zero"] = structural_zero
        estimates[f"{event}_upper_95_if_zero"] = -expm1(log(0.05) / n) if count == 0 and not structural_zero else None
    return estimates


def paired_sign_changes(
    joint: list[int], comparator: list[int], effect: float,
) -> dict[str, float]:
    """Compute joint-minus-comparator frequency changes over paired replicates."""
    joint_events = decision_events(joint, effect)
    comparison_events = decision_events(comparator, effect)
    estimates = {}
    for event, indicators in joint_events.items():
        difference = indicators.astype(int) - comparison_events[event].astype(int)
        estimates[f"{event}_delta"] = float(difference.mean())
        estimates[f"{event}_paired_mcse"] = float(difference.std(ddof=1) / sqrt(len(difference)))
    return estimates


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


STRESS_SEED = 20261203
STRESS_DONORS = ("Victoria", "Toronto and Oshawa", "Edmonton")
STRESS_TRAIN_MONTHS = 42
STRESS_MONTHS = 54
STRESS_FIT_SLACK = 0.10
STRESS_RADIUS = 0.35
STRESS_PRE_NOISE = 0.05
STRESS_WEIGHT_CONCENTRATION = (33, 15, 12)
STRESS_GRID_EFFECTS = (-0.50, -0.10, 0.10, 0.50)
STRESS_GRID_DRIFTS = (0.0, 0.05, 0.12)
STRESS_GRID_BUDGETS = (0.15, 0.35, 0.70)
STRESS_BOOTSTRAP_SEED = 20261204
STRESS_BOOTSTRAP_REPETITIONS = 400
STRESS_CALIBRATION_SEED = 20261205
STRESS_COVERAGE_TARGETS = (0.10, 0.25, 0.50, 0.75, 1.0)


@dataclass(frozen=True)
class StressDesign:
    name: str
    effect: float
    victoria_spillover: tuple[float, float] = (-0.32, -0.10)
    drift_to: int = 0
    drift_share: float = 0
    post_residual: tuple[float, float] = (0, 0)


STRESS_DESIGNS = (
    StressDesign("stable_positive", 0.10),
    StressDesign("stable_negative", -0.10),
    StressDesign("weight_drift_positive", 0.10, drift_share=0.12),
    StressDesign("weight_drift_negative", -0.10, drift_to=1, drift_share=0.12),
    StressDesign("post_residual_negative", -0.10, post_residual=(0.10, 0.40)),
    StressDesign("understated_budget_negative", -0.10, victoria_spillover=(-0.85, -0.45)),
    StressDesign("combined_negative", -0.10, victoria_spillover=(-0.70, -0.35),
                 drift_to=1, drift_share=0.05, post_residual=(-0.10, 0.25)),
)


def stress_draws(
    donor_pre: NDArray[np.float64], two_month_means: NDArray[np.float64], *, seed: int = STRESS_SEED,
) -> Iterator[tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64], float, float]]:
    """Replay common training, window, residual and spillover draws for each design."""
    rng = np.random.default_rng(seed)
    for _ in range(REPETITIONS):
        pre_weights = rng.dirichlet(STRESS_WEIGHT_CONCENTRATION)
        errors = rng.uniform(-STRESS_PRE_NOISE, STRESS_PRE_NOISE, len(donor_pre))
        treated_pre = np.einsum("ij,j->i", donor_pre, pre_weights) + errors
        donor_untreated = two_month_means[rng.integers(len(two_month_means))]
        residual_quantile, spillover_quantile = rng.random(2)
        yield pre_weights, treated_pre, donor_untreated, residual_quantile, spillover_quantile


def match_calls(signs: NDArray[np.int_], margins: NDArray[np.float64]) -> NDArray[np.int_]:
    """Keep the strongest signful calls at a common quota, with method axis first."""
    called = signs != 0
    quota = np.count_nonzero(called, axis=-1).min(axis=0)
    order = np.argsort(-np.where(called, margins, -np.inf), axis=-1, kind="stable")
    ranks = np.empty_like(order)
    np.put_along_axis(ranks, order, np.broadcast_to(np.arange(signs.shape[-1]), order.shape), axis=-1)
    return np.where(called & (ranks < np.expand_dims(quota, -1)), signs, 0)


def matched_abstention(
    signs: NDArray[np.int_], margins: NDArray[np.float64], effect: float,
    bootstrap_indices: NDArray[np.int_],
) -> list[dict[str, Any]]:
    """Compare decisions at equal abstention and replay the full rule in paired resamples."""
    decisions = match_calls(signs, margins)
    resampled = match_calls(signs[:, bootstrap_indices], margins[:, bootstrap_indices])
    expected_sign = np.sign(effect)
    correct = (decisions != 0) & (decisions == expected_sign)
    wrong = (decisions != 0) & (decisions != expected_sign)
    bootstrap_correct = np.mean((resampled != 0) & (resampled == expected_sign), axis=-1)
    bootstrap_wrong = np.mean((resampled != 0) & (resampled != expected_sign), axis=-1)
    n = signs.shape[-1]
    call_count = int(np.count_nonzero(decisions[0]))
    joint = METHODS.index("joint")
    rows = []
    for index, method in enumerate(METHODS):
        correct_count = int(np.count_nonzero(correct[index]))
        wrong_count = int(np.count_nonzero(wrong[index]))
        row = {
            "method": method, "repetitions": n, "raw_call_count": int(np.count_nonzero(signs[index])),
            "call_count": call_count, "abstain_count": n - call_count,
            "correct_sign_count": correct_count, "incorrect_sign_count": wrong_count,
            "wrong_given_call": wrong_count / call_count if call_count else None,
        }
        for event, event_array, bootstrap_rate in (
            ("correct_sign", correct, bootstrap_correct), ("incorrect_sign", wrong, bootstrap_wrong),
        ):
            joint_only = int(np.count_nonzero(event_array[joint] & ~event_array[index]))
            method_only = int(np.count_nonzero(event_array[index] & ~event_array[joint]))
            row[f"{event}_joint_only_count"] = joint_only
            row[f"{event}_method_only_count"] = method_only
            row[f"{event}_delta"] = (joint_only - method_only) / n
            difference = bootstrap_rate[joint] - bootstrap_rate[index]
            row[f"{event}_paired_bootstrap_se"] = float(np.std(difference, ddof=1))
        rows.append(row)
    return rows


def interval_signs(intervals: NDArray[np.float64]) -> NDArray[np.int_]:
    lower, upper = intervals[..., 0], intervals[..., 1]
    return np.where(lower > TOLERANCE, 1, np.where(upper < -TOLERANCE, -1, 0))


def risk_coverage(
    calibration: NDArray[np.float64], evaluation: NDArray[np.float64], effects: NDArray[np.float64],
) -> list[dict[str, Any]]:
    """Freeze thresholds on pooled calibration margins, then score independent intervals.

    Axes are design, method, paired draw and interval endpoint. Each design
    has equal weight, and all designs within a draw share the underlying data.
    """
    rows = []
    designs, _, draws, _ = evaluation.shape
    expected_sign = np.sign(effects[:, None])
    for index, method in enumerate(METHODS):
        cal = calibration[:, index]
        cal_signed = interval_signs(cal) != 0
        cal_margin = np.maximum(cal[..., 0], -cal[..., 1])
        ranked = np.sort(cal_margin[cal_signed])[::-1]

        test = evaluation[:, index]
        test_sign = interval_signs(test)
        test_margin = np.maximum(test[..., 0], -test[..., 1])
        for target in STRESS_COVERAGE_TARGETS:
            quota = ceil(target * cal_signed.size)
            # Once coverage exhausts the existing calls, keep all signful intervals.
            threshold = float(ranked[quota - 1]) if quota < len(ranked) else 0.0
            called = (test_sign != 0) & (test_margin >= threshold)
            wrong = called & (test_sign != expected_sign)
            call_count, wrong_count = int(called.sum()), int(wrong.sum())
            calls_per_draw = called.mean(axis=0)
            wrong_per_draw = wrong.mean(axis=0)
            coverage = float(calls_per_draw.mean())
            risk = wrong_count / call_count if call_count else None
            # Use the shared draw as the Monte Carlo unit. The ratio error
            # linearizes mean(wrong) / mean(called) at the frozen threshold.
            risk_mcse = None if risk is None else float(
                (wrong_per_draw - risk * calls_per_draw).std(ddof=1) / (sqrt(draws) * coverage)
            )
            rows.append({
                "method": method,
                "target_coverage": target,
                "calibration_threshold": threshold,
                "calibration_coverage": float(np.mean(cal_signed & (cal_margin >= threshold))),
                "calibration_repetitions": calibration.shape[2],
                "evaluation_coverage": coverage,
                "evaluation_coverage_mcse": float(calls_per_draw.std(ddof=1) / sqrt(draws)),
                "evaluation_call_count": call_count,
                "incorrect_sign_count": wrong_count,
                "wrong_given_call": risk,
                "wrong_given_call_mcse": risk_mcse,
                "repetitions": draws,
                "designs": designs,
            })
    return rows


GridCell = tuple[float, tuple[float, int | None], float]


def stress_grid_bounds(
    donor_pre: NDArray[np.float64], two_month_means: NDArray[np.float64], down: NDArray[np.float64],
    cells: list[GridCell], *, seed: int,
) -> NDArray[np.float64]:
    """Cross effects and drift destinations using common donor-side intervals."""
    bounds = np.empty((len(cells), len(METHODS), REPETITIONS, 2))
    stable = STRESS_DESIGNS[0]
    draws = stress_draws(donor_pre, two_month_means, seed=seed)
    for draw, (pre_weights, treated_pre, untreated, _, quantile) in enumerate(draws):
        min_shift, max_shift = stable.victoria_spillover
        observed = untreated + down * (min_shift + quantile * (max_shift - min_shift))
        # Effects and drift shift only the treated post-period outcome. Compute
        # donor-side endpoints once at y=0, then translate them by y in each cell.
        model = SyntheticControl(treated_pre, donor_pre, 0, observed)
        fit_error, weights = model.fit()
        fit_limit = fit_error + STRESS_FIT_SLACK
        no_spillover = model.gap_range(fit_limit)
        gap = model.gap(weights)
        victoria_weight = float(weights[0])
        intervals = {radius: np.array([
            no_spillover, (gap - radius * victoria_weight, gap), model.gap_range(fit_limit, radius, down),
        ]) for radius in STRESS_GRID_BUDGETS}
        baseline_post = float(untreated @ pre_weights)
        for index, (effect, (drift, target), radius) in enumerate(cells):
            target_post = baseline_post if target is None else float(untreated[target])
            treated_post = (1 - drift) * baseline_post + drift * target_post + effect
            bounds[index, :, draw, :] = intervals[radius] + treated_post
    return bounds


def stress_grid(
    donor_pre: NDArray[np.float64], two_month_means: NDArray[np.float64], down: NDArray[np.float64],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Report raw decisions, retrospective comparisons and frozen-threshold evaluation."""
    profiles: list[tuple[float, int | None]] = [(0.0, None)]
    profiles.extend((drift, target) for drift in STRESS_GRID_DRIFTS if drift > 0
                    for target in range(len(STRESS_DONORS)))
    cells = list(product(STRESS_GRID_EFFECTS, profiles, STRESS_GRID_BUDGETS))
    calibration = stress_grid_bounds(donor_pre, two_month_means, down, cells, seed=STRESS_CALIBRATION_SEED)
    bounds = stress_grid_bounds(donor_pre, two_month_means, down, cells, seed=STRESS_SEED)
    risk_rows = []
    for radius in STRESS_GRID_BUDGETS:
        indices = [index for index, cell in enumerate(cells) if cell[2] == radius]
        effects = np.array([cells[index][0] for index in indices])
        for row in risk_coverage(calibration[indices], bounds[indices], effects):
            risk_rows.append({"assumed_radius": radius, **row})

    bootstrap = np.random.default_rng(STRESS_BOOTSTRAP_SEED)
    bootstrap_indices = bootstrap.integers(REPETITIONS, size=(STRESS_BOOTSTRAP_REPETITIONS, REPETITIONS))
    legacy_rows, crossed_rows, matched_rows = [], [], []
    stable = STRESS_DESIGNS[0]
    for (effect, (drift, target), radius), intervals in zip(cells, bounds, strict=True):
        # At zero drift and a budget that includes all generated donor shifts,
        # the joint interval contains truth in every replicate by construction.
        admitted_by_design = (
            drift == 0
            and -radius <= stable.victoria_spillover[0] <= stable.victoria_spillover[1] <= 0
            and STRESS_PRE_NOISE <= STRESS_FIT_SLACK
        )
        cell = {
            "true_effect": effect,
            "drift_share": drift,
            "assumed_radius": radius,
        }
        target_name = None if target is None else STRESS_DONORS[target]
        lower, upper = intervals[..., 0], intervals[..., 1]
        margins = np.maximum(lower, -upper)
        signs = interval_signs(intervals)
        for method, estimates in zip(METHODS, signs, strict=True):
            row = {
                **cell, "method": method, "repetitions": REPETITIONS,
                **sign_tally(estimates.tolist(), effect, wrong_sign_impossible=method == "joint" and admitted_by_design),
            }
            crossed_rows.append({**row, "drift_target": target_name})
            if target is None or target == (0 if effect > 0 else 1):
                legacy_rows.append(row)
        for row in matched_abstention(signs, margins, effect, bootstrap_indices):
            matched_rows.append({**cell, "drift_target": target_name, **row})
    return legacy_rows, crossed_rows, matched_rows, risk_rows


def disjoint_risk_coverage(
    donor_pre: NDArray[np.float64], two_month_means: NDArray[np.float64], down: NDArray[np.float64],
) -> list[dict[str, Any]]:
    """Freeze thresholds on the earlier pseudo-post windows and score the later ones.

    The main risk and coverage table draws its calibration and evaluation
    windows from the same list. Here the two batches share no held-out month.
    Consecutive windows overlap by one month, so the middle window is left out.
    The training histories are still common to both batches.
    """
    profiles: list[tuple[float, int | None]] = [(0.0, None)]
    profiles.extend((drift, target) for drift in STRESS_GRID_DRIFTS if drift > 0
                    for target in range(len(STRESS_DONORS)))
    cells = list(product(STRESS_GRID_EFFECTS, profiles, STRESS_GRID_BUDGETS))
    half = len(two_month_means) // 2
    calibration = stress_grid_bounds(
        donor_pre, two_month_means[:half], down, cells, seed=STRESS_CALIBRATION_SEED)
    evaluation = stress_grid_bounds(donor_pre, two_month_means[half + 1:], down, cells, seed=STRESS_SEED)
    rows = []
    for radius in STRESS_GRID_BUDGETS:
        indices = [index for index, cell in enumerate(cells) if cell[2] == radius]
        effects = np.array([cells[index][0] for index in indices])
        for row in risk_coverage(calibration[indices], evaluation[indices], effects):
            rows.append({"assumed_radius": radius, "calibration_windows": half,
                         "evaluation_windows": len(two_month_means) - half - 1, **row})
    return rows


def simulate_stress(donor_history: NDArray[np.float64]) -> dict[str, Any]:
    """Test a known-effect design on the pre-tax donor histories in log points.

    Columns follow STRESS_DONORS. The first 42 months are used for fitting and
    the final 12 months supply 11 possible two-month pseudo-post windows.
    """
    if donor_history.shape != (STRESS_MONTHS, len(STRESS_DONORS)) or not np.isfinite(donor_history).all():
        raise ValueError("Expected 54 finite monthly outcomes for the three stress-study donors")

    donor_pre = donor_history[:STRESS_TRAIN_MONTHS]
    holdout = donor_history[STRESS_TRAIN_MONTHS:]
    two_month_means = (holdout[:-1] + holdout[1:]) / 2
    down = np.array([1.0, 0.0, 0.0])
    up = np.zeros(len(STRESS_DONORS))
    vertices = np.eye(len(STRESS_DONORS))
    rows = []
    summaries = []
    paired_rows = []

    for design in STRESS_DESIGNS:
        admitted_by_design = (
            design.drift_share == 0
            and -STRESS_RADIUS <= design.victoria_spillover[0] <= design.victoria_spillover[1] <= 0
            and design.post_residual == (0, 0)
            and STRESS_PRE_NOISE <= STRESS_FIT_SLACK
        )
        method_runs: dict[str, list[tuple[float, float]]] = {method: [] for method in METHODS}
        validity: dict[str, list[bool]] = {
            "weight_admitted": [], "spillover_admitted": [], "residual_zero": [],
            "true_configuration_admitted": [],
        }
        for pre_weights, treated_pre, donor_untreated, residual_quantile, spillover_quantile in stress_draws(
            donor_pre, two_month_means,
        ):
            post_weights = (1 - design.drift_share) * pre_weights + design.drift_share * vertices[design.drift_to]
            residual = design.post_residual[0] + residual_quantile * (design.post_residual[1] - design.post_residual[0])
            shift = design.victoria_spillover[0] + spillover_quantile * (
                design.victoria_spillover[1] - design.victoria_spillover[0]
            )
            treated_post = float(donor_untreated @ post_weights) + residual + design.effect
            donor_observed = donor_untreated + down * shift

            model = SyntheticControl(treated_pre, donor_pre, treated_post, donor_observed)
            fit_error, weights = model.fit()
            fit_limit = fit_error + STRESS_FIT_SLACK
            gap = model.gap(weights)
            intervals = {
                "weights_only": model.gap_range(fit_limit),
                "spillover_only": (gap - STRESS_RADIUS * float(down @ weights), gap),
                "joint": model.gap_range(fit_limit, STRESS_RADIUS, down, up),
            }
            weight_admitted = model.pre_error(post_weights) <= fit_limit + TOLERANCE
            spillover_admitted = -STRESS_RADIUS - TOLERANCE <= shift <= TOLERANCE
            residual_zero = abs(residual) <= TOLERANCE
            admitted = weight_admitted and spillover_admitted and residual_zero
            validity["weight_admitted"].append(weight_admitted)
            validity["spillover_admitted"].append(spillover_admitted)
            validity["residual_zero"].append(residual_zero)
            validity["true_configuration_admitted"].append(admitted)

            lower, upper = intervals["joint"]
            if admitted and not lower - TOLERANCE <= design.effect <= upper + TOLERANCE:
                raise AssertionError(f"Joint range omits an admissible stress-study effect in {design.name}")
            for method, interval in intervals.items():
                method_runs[method].append(interval)

        method_decisions = {method: [sign(interval) for interval in intervals] for method, intervals in method_runs.items()}
        for method, intervals in method_runs.items():
            decisions = method_decisions[method]
            widths = np.array([upper - lower for lower, upper in intervals])
            coverage, coverage_mcse = rate([
                lower - TOLERANCE <= design.effect <= upper + TOLERANCE for lower, upper in intervals
            ])
            zero_excluded, zero_excluded_mcse = rate([decision != 0 for decision in decisions])
            rows.append({
                "scenario": design.name,
                "method": method,
                "true_effect": design.effect,
                "coverage": coverage,
                "coverage_mcse": coverage_mcse,
                "zero_excluded": zero_excluded,
                "zero_excluded_mcse": zero_excluded_mcse,
                **sign_tally(decisions, design.effect, wrong_sign_impossible=method == "joint" and admitted_by_design),
                "mean_interval_width": float(widths.mean()),
                "mean_interval_width_mcse": float(widths.std(ddof=1) / sqrt(REPETITIONS)),
            })
        for method in ("weights_only", "spillover_only"):
            paired_rows.append({
                "scenario": design.name,
                "comparator": method,
                "repetitions": REPETITIONS,
                **paired_sign_changes(method_decisions["joint"], method_decisions[method], design.effect),
            })
        summary: dict[str, Any] = {
            "scenario": design.name,
            "true_effect": design.effect,
            "true_victoria_spillover_range": design.victoria_spillover,
            "drift_target": STRESS_DONORS[design.drift_to] if design.drift_share else None,
            "drift_share": design.drift_share,
            "post_residual_range": design.post_residual,
        }
        for metric, indicators in validity.items():
            summary[metric], summary[f"{metric}_mcse"] = rate(indicators)
        summaries.append(summary)

    grid_rows, crossed_grid_rows, matched_abstention_rows, risk_coverage_rows = stress_grid(
        donor_pre, two_month_means, down,
    )
    return {
        "seed": STRESS_SEED,
        "repetitions_per_scenario": REPETITIONS,
        "donors": STRESS_DONORS,
        "training_months": STRESS_TRAIN_MONTHS,
        "pseudo_post_windows": len(two_month_means),
        "assumed_radius": STRESS_RADIUS,
        "fit_slack": STRESS_FIT_SLACK,
        "pre_residual_halfwidth": STRESS_PRE_NOISE,
        "weight_concentration": STRESS_WEIGHT_CONCENTRATION,
        "rows": rows,
        "scenario_summary": summaries,
        "paired_rows": paired_rows,
        "grid_rows": grid_rows,
        "crossed_grid_rows": crossed_grid_rows,
        "matched_abstention_rows": matched_abstention_rows,
        "matched_abstention_bootstrap_seed": STRESS_BOOTSTRAP_SEED,
        "matched_abstention_bootstrap_repetitions": STRESS_BOOTSTRAP_REPETITIONS,
        "risk_coverage_rows": risk_coverage_rows,
        "risk_coverage_disjoint_rows": disjoint_risk_coverage(donor_pre, two_month_means, down),
        "risk_coverage_calibration_seed": STRESS_CALIBRATION_SEED,
        "risk_coverage_evaluation_seed": STRESS_SEED,
    }
