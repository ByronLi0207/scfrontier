"""Rebuild the Vancouver analysis, donor diagnostics and simulation tables."""

from __future__ import annotations

import csv
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from scfrontier import SyntheticControl

from fetch_data import PANEL_SHA256
from simulate import STRESS_DONORS, simulate, simulate_stress

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "data/panel.csv"
OUTPUT = ROOT / "validation"
TREATED = "Vancouver"
ANCHOR = "2012-01"
FIT_END = "2016-06"
POST = ("2016-08", "2016-09")
DEFAULT = "victoria_down"
DEFAULT_SLACK = 0.10
SLACK_GRID = tuple(index / 100 for index in range(61))
BLOCK_TRAIN_MONTHS = 24
BLOCK_GAP_MONTHS = 1
BLOCK_TARGET_MONTHS = 2
BLOCK_FIRST = "2014-03"
BLOCK_BACKTEST_FIRST = "2015-07"
SPATIAL_PERCENTILE = 90
EPS = 1e-8

FloatArray = NDArray[np.float64]
Record = dict[str, Any]


@dataclass(frozen=True)
class Scenario:
    label: str
    down: tuple[str, ...] = ()
    up: tuple[str, ...] = ()
    anchor: str | None = ANCHOR
    omit: str | None = None


SCENARIOS = {
    DEFAULT: Scenario("Victoria down", ("Victoria",)),
    "victoria_up": Scenario("Victoria up", up=("Victoria",)),
    "victoria_both": Scenario("Victoria, either direction", ("Victoria",), ("Victoria",)),
    "victoria_excluded": Scenario("Victoria excluded", omit="Victoria"),
    "west_down": Scenario("Western donors down", ("Victoria", "Calgary", "Edmonton", "Saskatoon")),
    "mixed": Scenario("Victoria down, Alberta donors up", ("Victoria",), ("Calgary", "Edmonton")),
    "base_2007": Scenario("Published 2007 base, Victoria down", ("Victoria",), anchor=None),
    "base_2013": Scenario("January 2013 rebase, Victoria down", ("Victoria",), anchor="2013-01"),
}


@dataclass(frozen=True)
class Panel:
    months: tuple[str, ...]
    cities: tuple[str, ...]
    values: FloatArray

    def log_outcomes(self, anchor: str | None) -> FloatArray:
        if anchor is None:
            return 100 * np.log(self.values)
        return 100 * np.log(self.values / self.values[self.months.index(anchor)])


def read_panel() -> Panel:
    if sha256(PANEL.read_bytes()).hexdigest() != PANEL_SHA256:
        raise ValueError("Frozen panel SHA-256 changed. Run scripts/fetch_data.py to rebuild it.")
    with PANEL.open(encoding="utf-8", newline="") as file:
        header, *rows = csv.reader(file)
    return Panel(
        tuple(row[0] for row in rows), tuple(header[1:]),
        np.array([row[1:] for row in rows], dtype=float),
    )


def build_model(
    panel: Panel, scenario: Scenario, fit_count: int, post_indices: list[int],
    *, fit_start: int = 0, counterfactual_residual: float = 0.0,
    fixed_victoria_shift: float = 0.0, treated: str = TREATED,
) -> tuple[SyntheticControl, tuple[str, ...], FloatArray, FloatArray]:
    donors = tuple(city for city in panel.cities if city not in (treated, scenario.omit))
    donor_columns = [panel.cities.index(city) for city in donors]
    treated_column = panel.cities.index(treated)
    outcomes = panel.log_outcomes(scenario.anchor)
    post = outcomes[post_indices].mean(axis=0)
    if fixed_victoria_shift:
        post[panel.cities.index("Victoria")] -= fixed_victoria_shift
    treated_post = post[treated_column]
    donor_post = post[donor_columns]
    if counterfactual_residual:
        # Apply the residual after shifting the common post-period origin.
        donor_post = donor_post - treated_post
        treated_post = -counterfactual_residual
    model = SyntheticControl(
        outcomes[fit_start:fit_count, treated_column], outcomes[fit_start:fit_count, donor_columns],
        treated_post, donor_post,
    )
    down = np.array([city in scenario.down for city in donors], dtype=float)
    up = np.array([city in scenario.up for city in donors], dtype=float)
    return model, donors, down, up


def named(values: FloatArray | None, donors: tuple[str, ...]) -> dict[str, float] | None:
    if values is None:
        return None
    return {city: float(value) for city, value in zip(donors, values) if abs(value) > 1e-13}


def zero_slack(model: SyntheticControl, fit_error: float) -> tuple[float | None, float | None]:
    tolerance = model.tolerance_to_zero()
    return tolerance, None if tolerance is None else max(0.0, tolerance - fit_error)


def frontier_point(
    model: SyntheticControl, donors: tuple[str, ...], down: FloatArray, up: FloatArray,
    fit_error: float, slack: float,
) -> Record:
    tolerance = fit_error + slack
    lower, upper = model.gap_range(tolerance)
    result = model.breakdown(tolerance, down, up)
    at_radius = (None, None)
    if result.radius is not None:
        at_radius = model.gap_range(tolerance, result.radius, down, up)
        if not at_radius[0] <= EPS or not at_radius[1] >= -EPS:
            raise AssertionError("Claimed threshold does not admit a zero gap")
        if result.radius > 1e-5:
            below = model.gap_range(tolerance, result.radius - 1e-5, down, up)
            if below[0] <= EPS and below[1] >= -EPS:
                raise AssertionError("Zero is attained below the claimed threshold")
        if result.weights is None or result.spillover is None:
            raise AssertionError("A finite threshold has no witness")
        if np.any(result.spillover < -result.radius * down - EPS) or np.any(result.spillover > result.radius * up + EPS):
            raise AssertionError("Witness spillover violates its specified box")
    return {
        "slack": slack, "tolerance": tolerance, "lower": lower, "upper": upper,
        "radius": result.radius, "status": result.status,
        "weights": named(result.weights, donors), "spillover": named(result.spillover, donors),
        "gap": result.gap, "correction": result.correction, "pre_error": result.pre_error,
        "adjusted_gap": result.adjusted_gap,
        "lower_at_radius": at_radius[0], "upper_at_radius": at_radius[1],
    }


def empirical_scenarios(panel: Panel, fit_count: int, post_indices: list[int]) -> dict[str, Record]:
    scenarios = {}
    for scenario_id, scenario in SCENARIOS.items():
        model, donors, down, up = build_model(panel, scenario, fit_count, post_indices)
        fit_error, weights = model.fit()
        zero_tolerance, minimum_slack = zero_slack(model, fit_error)
        frontier = [frontier_point(model, donors, down, up, fit_error, slack) for slack in SLACK_GRID]
        scenarios[scenario_id] = {
            "label": scenario.label, "anchor": scenario.anchor or "2007 (published base)",
            "donor_count": len(donors), "down": list(scenario.down), "up": list(scenario.up),
            "omitted_donor": scenario.omit, "fit_error": fit_error, "fit_gap": model.gap(weights),
            "fit_weights": named(weights, donors), "zero_slack": minimum_slack,
            "zero_tolerance": zero_tolerance, "frontier": frontier,
        }
    return scenarios


def holdout(
    panel: Panel, fit_count: int, post_indices: list[int], actual_fit_gap: float,
    actual_min_gap: float,
) -> Record:
    train_count = fit_count - 12
    model, donors, *_ = build_model(panel, SCENARIOS[DEFAULT], train_count, post_indices)
    train_error, weights = model.fit()
    donor_columns = [panel.cities.index(city) for city in donors]
    outcomes = panel.log_outcomes(ANCHOR)[train_count:fit_count]
    predicted = np.einsum("ij,j->i", outcomes[:, donor_columns], weights)
    errors = outcomes[:, panel.cities.index(TREATED)] - predicted
    months = panel.months[train_count:fit_count]
    pair_gaps = [float(gap) for gap in (errors[1:] + errors[:-1]) / 2]
    pairs = [
        {"start": start, "end": end, "gap": gap}
        for start, end, gap in zip(months[:-1], months[1:], pair_gaps, strict=True)
    ]
    return {
        "train_fit_error": train_error, "holdout_max_error": float(np.max(np.abs(errors))),
        "holdout_ends": [panel.months[train_count], panel.months[fit_count - 1]],
        "holdout_gaps": [float(value) for value in errors], "train_months": train_count,
        "train_weights": named(weights, donors),
        "two_month": {
            "count": len(pairs), "min": min(pair_gaps), "max": max(pair_gaps),
            "median_absolute": float(np.median(np.abs(pair_gaps))),
            "at_least_actual_gap": sum(gap >= actual_fit_gap - EPS for gap in pair_gaps),
            "absolute_at_least_actual_min_gap": sum(abs(gap) >= actual_min_gap - EPS for gap in pair_gaps),
            "rows": pairs,
        },
    }


def distance_to_zero(lower: float, upper: float) -> float:
    """Smallest symmetric additive error budget that makes zero attainable."""
    return max(lower, -upper, 0.0)


def block_forecast(panel: Panel, scenario: Scenario, start: int, split: str, treated: str) -> Record:
    end_train = start - BLOCK_GAP_MONTHS
    start_train = end_train - BLOCK_TRAIN_MONTHS
    target = list(range(start, start + BLOCK_TARGET_MONTHS))
    model, *_ = build_model(panel, scenario, end_train, target, fit_start=start_train, treated=treated)
    error, weights = model.fit()
    gap = model.gap(weights)
    row = {
        "anchor": scenario.anchor or "published_2007", "split": split,
        "train_start": panel.months[start_train], "train_end": panel.months[end_train - 1],
        "post_start": panel.months[start], "post_end": panel.months[target[-1]],
        "fit_error": error,
    }
    if split == "policy":
        return {**row, "observed_gap": gap}
    row = {**row, "gap": gap, "absolute_error": abs(gap)}
    if split == "backtest":
        # The main analysis admits every weight vector within the default fit
        # allowance. Later gaps are also scored over that whole set, at the
        # weights nearest to and farthest from zero.
        lower, upper = model.gap_range(error + DEFAULT_SLACK)
        row |= {"gap_lower": lower, "gap_upper": upper,
                "least_absolute_error": distance_to_zero(lower, upper),
                "greatest_absolute_error": max(abs(lower), abs(upper))}
    return row


def block_starts(panel: Panel, fit_count: int) -> tuple[list[int], list[int]]:
    first = panel.months.index(BLOCK_FIRST)
    backtest_first = panel.months.index(BLOCK_BACKTEST_FIRST)
    starts = range(first, fit_count - BLOCK_TARGET_MONTHS + 1, BLOCK_TARGET_MONTHS)
    return [i for i in starts if i < backtest_first], [i for i in starts if i >= backtest_first]


def blocked_calibration(
    panel: Panel, fit_count: int, post_indices: list[int] | None = None, *, treated: str = TREATED,
) -> Record:
    """Choose the anchor and error budget before testing later equal-length blocks."""
    specifications = [SCENARIOS[key] for key in (DEFAULT, "base_2007", "base_2013")]
    early, late = block_starts(panel, fit_count)
    calibration_rows = [
        [block_forecast(panel, scenario, i, "calibration", treated) for i in early]
        for scenario in specifications
    ]
    candidates = [
        {"anchor": rows[0]["anchor"], "calibration_mae": float(np.mean([row["absolute_error"] for row in rows]))}
        for rows in calibration_rows
    ]
    best = min(range(len(candidates)), key=lambda i: candidates[i]["calibration_mae"])
    selected = specifications[best]
    budget = max(row["absolute_error"] for row in calibration_rows[best])
    backtest = [block_forecast(panel, selected, i, "backtest", treated) for i in late]
    for row in backtest:
        row["covered"] = row["absolute_error"] <= budget
    return {
        "train_months": BLOCK_TRAIN_MONTHS, "gap_months": BLOCK_GAP_MONTHS,
        "target_months": BLOCK_TARGET_MONTHS, "candidates": candidates,
        "selected_anchor": candidates[best]["anchor"], "error_budget": budget,
        "calibration_count": len(early), "backtest_count": len(late),
        "backtest_covered": sum(row["covered"] for row in backtest),
        "rows": [row for rows in calibration_rows for row in rows] + backtest,
        "policy": None if post_indices is None else block_forecast(
            panel, selected, post_indices[0], "policy", treated,
        ),
    }


def fixed_anchor_budget(panel: Panel, focal: str, early_starts: list[int]) -> tuple[float, list[Record]]:
    """Freeze a percentile budget without using the target market or later gaps."""
    reference_scenario = replace(SCENARIOS[DEFAULT], omit=focal)
    references = []
    for reference in panel.cities:
        if reference == focal:
            continue
        forecasts = [block_forecast(panel, reference_scenario, start, "calibration", reference)
                     for start in early_starts]
        largest = max(forecasts, key=lambda row: row["absolute_error"])
        references.append({
            "market": focal, "reference_market": reference, "anchor": ANCHOR,
            "donor_count": len(panel.cities) - 2, "calibration_count": len(forecasts),
            "calibration_start": forecasts[0]["post_start"], "calibration_end": forecasts[-1]["post_end"],
            "maximum_post_start": largest["post_start"], "maximum_post_end": largest["post_end"],
            "maximum_absolute_error": largest["absolute_error"],
        })
    maxima = sorted(row["maximum_absolute_error"] for row in references)
    return maxima[ceil(SPATIAL_PERCENTILE * len(maxima) / 100) - 1], references


def spatial_calibration(panel: Panel, fit_count: int, vancouver: Record) -> Record:
    """Apply the same pre-policy protocol to every alternative focal market."""
    by_city = {TREATED: vancouver}
    by_city.update({city: blocked_calibration(panel, fit_count, treated=city)
                    for city in panel.cities if city != TREATED})
    early_budgets = {city: result["error_budget"] for city, result in by_city.items()}
    dominant_market = max(early_budgets, key=early_budgets.__getitem__)
    early_starts, late_starts = block_starts(panel, fit_count)
    rows = []
    fixed_rows = []
    fixed_references = []
    markets = []
    for city in panel.cities:
        result = by_city[city]
        # Other-city maxima are determined only from their calibration blocks.
        other_markets = sorted((name for name in panel.cities if name != city),
                               key=early_budgets.__getitem__, reverse=True)
        other_source = other_markets[0]
        other_budget = early_budgets[other_source]
        trimmed_budget = early_budgets[next(name for name in other_markets if name != dominant_market)]
        selected = [row for row in result["rows"] if row["anchor"] == result["selected_anchor"]]
        late = [row for row in selected if row["split"] == "backtest"]
        other_covered = sum(row["absolute_error"] <= other_budget for row in late)
        trimmed_covered = sum(row["absolute_error"] <= trimmed_budget for row in late)
        vancouver_covered = sum(row["absolute_error"] <= vancouver["error_budget"] for row in late)
        p90, references = fixed_anchor_budget(panel, city, early_starts)
        fixed_late = late if result["selected_anchor"] == ANCHOR else [
            block_forecast(panel, SCENARIOS[DEFAULT], start, "backtest", city) for start in late_starts
        ]
        fixed_covered = sum(row["absolute_error"] <= p90 for row in fixed_late)
        fixed_some = sum(row["least_absolute_error"] <= p90 for row in fixed_late)
        fixed_all = sum(row["greatest_absolute_error"] <= p90 for row in fixed_late)
        other_some = sum(row["least_absolute_error"] <= other_budget for row in late)
        other_all = sum(row["greatest_absolute_error"] <= other_budget for row in late)
        markets.append({
            "market": city, "selected_anchor": result["selected_anchor"], "donor_count": len(panel.cities) - 1,
            "calibration_count": result["calibration_count"], "backtest_count": result["backtest_count"],
            "own_budget": result["error_budget"], "own_budget_covered": result["backtest_covered"],
            "leave_city_out_source": other_source, "leave_city_out_budget": other_budget,
            "leave_city_out_covered": other_covered,
            "leave_city_out_excluding_dominant_budget": trimmed_budget,
            "leave_city_out_excluding_dominant_covered": trimmed_covered,
            "vancouver_budget_covered": vancouver_covered,
            "fixed_anchor_p90_budget": p90, "fixed_anchor_p90_covered": fixed_covered,
            "fixed_anchor_p90_covered_some_weights": fixed_some,
            "fixed_anchor_p90_covered_all_weights": fixed_all,
            "leave_city_out_covered_some_weights": other_some,
            "leave_city_out_covered_all_weights": other_all,
        })
        rows.extend({"market": city, **row} for row in selected)
        fixed_references.extend(references)
        fixed_rows.extend({"market": city, **row, "covered": row["absolute_error"] <= p90, "budget": p90}
                          for row in fixed_late)
    focal = next(row for row in markets if row["market"] == TREATED)
    peers = [row for row in markets if row["market"] != TREATED]
    return {
        "market_count": len(peers), "backtest_count": sum(row["backtest_count"] for row in peers),
        "own_budget_covered": sum(row["own_budget_covered"] for row in peers),
        "leave_city_out_covered": sum(row["leave_city_out_covered"] for row in peers),
        "leave_city_out_covered_some_weights": sum(row["leave_city_out_covered_some_weights"] for row in peers),
        "leave_city_out_covered_all_weights": sum(row["leave_city_out_covered_all_weights"] for row in peers),
        "dominant_budget_market": dominant_market,
        "dominant_budget_peer_count": sum(row["leave_city_out_source"] == dominant_market for row in peers),
        "leave_city_out_excluding_dominant_covered": sum(
            row["leave_city_out_excluding_dominant_covered"] for row in peers
        ),
        "vancouver_budget_covered": sum(row["vancouver_budget_covered"] for row in peers),
        "vancouver_backtest_count": focal["backtest_count"],
        "vancouver_leave_city_out_covered": focal["leave_city_out_covered"],
        "vancouver_leave_city_out_budget": focal["leave_city_out_budget"],
        "vancouver_leave_city_out_excluding_dominant_budget": focal["leave_city_out_excluding_dominant_budget"],
        "vancouver_leave_city_out_excluding_dominant_covered": focal["leave_city_out_excluding_dominant_covered"],
        "fixed_anchor_p90": {
            "anchor": ANCHOR, "percentile": SPATIAL_PERCENTILE,
            "covered": sum(row["fixed_anchor_p90_covered"] for row in peers),
            "covered_some_weights": sum(row["fixed_anchor_p90_covered_some_weights"] for row in peers),
            "covered_all_weights": sum(row["fixed_anchor_p90_covered_all_weights"] for row in peers),
            "vancouver_covered_some_weights": focal["fixed_anchor_p90_covered_some_weights"],
            "vancouver_covered_all_weights": focal["fixed_anchor_p90_covered_all_weights"],
            "count": sum(row["backtest_count"] for row in peers),
            "vancouver_budget": focal["fixed_anchor_p90_budget"],
            "vancouver_covered": focal["fixed_anchor_p90_covered"],
            "vancouver_count": focal["backtest_count"],
            "references": fixed_references, "rows": fixed_rows,
        },
        "rows": rows, "markets": markets,
    }


def monthly_policy_window(panel: Panel, fit_count: int, post_indices: list[int], primary: Record) -> Record:
    """Keep the pre-tax fit fixed and change only the observed outcome month."""
    rows = []
    for index in post_indices:
        model, donors, down, up = build_model(panel, SCENARIOS[DEFAULT], fit_count, [index])
        weights = np.array([primary["fit_weights"].get(donor, 0.0) for donor in donors])
        point = frontier_point(model, donors, down, up, primary["fit_error"], DEFAULT_SLACK)
        rows.append({"month": panel.months[index], "fit_error": primary["fit_error"],
                     "observed_gap": model.gap(weights), **point})
    return {"fit_end": panel.months[fit_count - 1], "slack": DEFAULT_SLACK, "rows": rows}


def weight_quantifier_comparison(
    panel: Panel, fit_count: int, post_indices: list[int], point: Record, early_budget: float,
) -> Record:
    """Compare union and intersection over one weight set at fixed donor shifts."""
    tolerance = point["tolerance"]
    rows = []
    for case, shift in (("no_spillover", 0.0), ("baseline_erasing_shift", -point["radius"])):
        model, _, _, _ = build_model(
            panel, SCENARIOS[DEFAULT], fit_count, post_indices, fixed_victoria_shift=shift,
        )
        lower, upper = model.gap_range(tolerance)
        for label, budget in (
            ("exact_prediction", 0.0),
            ("existential_zero_budget", distance_to_zero(point["lower"], point["upper"])),
            ("early_block_budget", early_budget),
        ):
            existential = (lower - budget, upper + budget)
            universal = (upper - budget, lower + budget)
            universal_feasible = universal[0] <= universal[1]
            rows.append({
                "case": case, "victoria_shift": shift, "budget_case": label, "budget": budget,
                "gap_lower": lower, "gap_upper": upper,
                "existential_zero_budget": distance_to_zero(lower, upper),
                "universal_zero_budget": max(abs(lower), abs(upper)),
                "existential_lower": existential[0], "existential_upper": existential[1],
                "existential_zero": existential[0] <= EPS and existential[1] >= -EPS,
                "universal_required_lower": universal[0], "universal_required_upper": universal[1],
                "universal_feasible": universal_feasible,
                "universal_zero": universal_feasible and universal[0] <= EPS and universal[1] >= -EPS,
            })
    return {"tolerance": tolerance, "rows": rows}


def placebos(
    panel: Panel, fit_count: int, actual_fit_gap: float, actual_radius: float, actual_zero_slack: float,
) -> Record:
    rows = []
    fits = []
    for start in range(25, fit_count - 1):
        # The first train uses 24 months, then omits one month like the actual fit.
        train_count = start - 1
        post_indices = [start, start + 1]
        model, _, down, up = build_model(panel, SCENARIOS[DEFAULT], train_count, post_indices)
        error, weights = model.fit()
        lower, upper = model.gap_range(error + DEFAULT_SLACK)
        point = model.breakdown(error + DEFAULT_SLACK, down, up)
        _, minimum_slack = zero_slack(model, error)
        fits.append((model, error))
        rows.append({
            "start": panel.months[start], "end": panel.months[start + 1],
            "fit_months": train_count, "fit_error": error, "fit_gap": model.gap(weights),
            "lower": lower, "upper": upper, "radius": point.radius, "status": point.status,
            "zero_slack": minimum_slack, "residual_budget_at_default": distance_to_zero(lower, upper),
        })
    finite_slacks = [row["zero_slack"] for row in rows if row["zero_slack"] is not None]
    median_slack = float(np.median(finite_slacks))
    calibration = []
    for label, slack in (
        ("Best fit", 0.0), ("Default slack", DEFAULT_SLACK),
        ("Actual window's zero-spillover crossing", actual_zero_slack),
        ("Median crossing among finite rolling windows", median_slack),
    ):
        bounds = [model.gap_range(error + slack) for model, error in fits]
        budgets = [distance_to_zero(lower, upper) for lower, upper in bounds]
        widths = [upper - lower for lower, upper in bounds]
        calibration.append({
            "label": label, "slack": slack, "windows_bracketing_zero": sum(b <= EPS for b in budgets),
            "median_residual_budget": float(np.median(budgets)),
            "median_interval_width": float(np.median(widths)),
        })
    return {
        "count": len(rows), "positive_fit_gaps": sum(row["fit_gap"] > EPS for row in rows),
        "fit_gaps_at_least_actual": sum(row["fit_gap"] >= actual_fit_gap - EPS for row in rows),
        "zero_no_spillover_at_default": sum(row["status"] == "zero" for row in rows),
        "zero_no_spillover_by_actual_slack": sum(slack <= actual_zero_slack + EPS for slack in finite_slacks),
        "zero_slack_median": median_slack, "finite_zero_slack_count": len(finite_slacks),
        "fit_slack_calibration": calibration,
        "finite_downward": sum(row["status"] == "finite" for row in rows),
        "finite_downward_above_actual": sum(
            row["status"] == "finite" and row["radius"] >= actual_radius - EPS for row in rows
        ),
        "fit_gap_min": min(row["fit_gap"] for row in rows),
        "fit_gap_max": max(row["fit_gap"] for row in rows),
        "fit_gap_abs_median": float(np.median([abs(row["fit_gap"]) for row in rows])),
        "rows": rows,
    }


def counterfactual_error(
    panel: Panel, fit_count: int, post_indices: list[int], primary: Record,
    rolling_median: float, holdout_median: float,
) -> Record:
    """Add a symmetric bound on the untreated Vancouver prediction error."""
    scenario = SCENARIOS[DEFAULT]
    model, donors, down, up = build_model(panel, scenario, fit_count, post_indices)
    point = primary["frontier"][SLACK_GRID.index(DEFAULT_SLACK)]
    lower, upper, tolerance = point["lower"], point["upper"], point["tolerance"]
    zero_budget = distance_to_zero(lower, upper)
    direction = 1 if lower > 0 else -1 if upper < 0 else 0
    rows = []
    for label, budget in (
        ("Exact post-window fit", 0.0),
        ("Half the zero-spillover error needed", zero_budget / 2),
        ("Smallest error that suffices with zero spillover", zero_budget),
        ("Median absolute rolling two-month forecast gap", rolling_median),
        ("Median absolute fixed-holdout two-month gap", holdout_median),
    ):
        # With nonnegative weights the nearest endpoint moves toward zero by the
        # full error budget. A larger budget needs only the error at first contact.
        residual = direction * min(budget, zero_budget)
        if budget >= zero_budget:
            # A common shift on every donor has weighted mass one. Use this
            # equivalent optimization to find the first-contact weights, then
            # report the shift as treated prediction error and zero spillover.
            units = np.ones(len(donors))
            result = model.breakdown(tolerance, units, units)
            radius, status = 0.0, "zero"
            correction, spillover = 0.0, np.zeros(len(donors))
        else:
            shifted, *_ = build_model(panel, scenario, fit_count, post_indices, counterfactual_residual=residual)
            result = shifted.breakdown(tolerance, down, up)
            radius, status = result.radius, result.status
            correction, spillover = result.correction, result.spillover
        gap = model.gap(result.weights) if result.weights is not None else None
        zero_residual = None
        if radius is not None:
            adjusted = model.gap_range(tolerance, radius, down, up)
            zero_residual = gap + correction - residual
            if abs(zero_residual) > EPS or distance_to_zero(*adjusted) > budget + EPS:
                raise AssertionError("Counterfactual error witness does not attain zero")
            if radius > 1e-5:
                below = model.gap_range(tolerance, radius - 1e-5, down, up)
                if distance_to_zero(*below) <= budget + EPS:
                    raise AssertionError("Counterfactual error threshold was not minimal")
        rows.append({
            "label": label, "budget": budget, "radius": radius, "status": status,
            "lower_no_spillover": lower - budget, "upper_no_spillover": upper + budget,
            "counterfactual_residual": residual if gap is not None else None,
            "observed_gap": gap, "spillover_correction": correction,
            "adjusted_gap": zero_residual, "fit_error": result.pre_error,
            "weights": named(result.weights, donors), "spillover": named(spillover, donors),
        })

    # Every fit cap includes the minimax weights. On caps where the baseline
    # interval misses zero, its side is therefore the sign of this fixed gap.
    fit_direction = 1 if primary["fit_gap"] >= 0 else -1
    slices = []
    for budget in (0.0, zero_budget / 2, zero_budget):
        shifted, *_ = build_model(panel, scenario, fit_count, post_indices,
                                 counterfactual_residual=fit_direction * budget)
        _, crossing = zero_slack(shifted, primary["fit_error"])
        frontier = []
        for row in primary["frontier"]:
            if budget == 0:
                radius, status = row["radius"], row["status"]
            elif distance_to_zero(row["lower"], row["upper"]) <= budget:
                radius, status = 0.0, "zero"
            else:
                result = shifted.breakdown(row["tolerance"], down, up)
                radius, status = result.radius, result.status
                if radius is not None:
                    at_radius = model.gap_range(row["tolerance"], radius, down, up)
                    if distance_to_zero(*at_radius) > budget + EPS:
                        raise AssertionError("Prediction-error slice does not attain zero")
                    if radius > 1e-5:
                        below = model.gap_range(row["tolerance"], radius - 1e-5, down, up)
                        if distance_to_zero(*below) <= budget + EPS:
                            raise AssertionError("Prediction-error slice threshold was not minimal")
            frontier.append({"slack": row["slack"], "radius": radius, "status": status})
        slices.append({"budget": budget, "zero_slack": crossing, "frontier": frontier})
    return {"tolerance": tolerance, "zero_spillover_budget": zero_budget, "rows": rows, "slices": slices}


def common_fit_cap(
    panel: Panel, fit_count: int, post_indices: list[int], scenarios: dict[str, Record], cap: float,
) -> Record:
    """Compare same-index specifications at the primary absolute fit cap."""
    rows = []
    for scenario_id, scenario in SCENARIOS.items():
        error = scenarios[scenario_id]["fit_error"]
        radius = lower = upper = None
        if scenario.anchor != ANCHOR:
            status = "different_anchor"
        elif error > cap + EPS:
            status = "infeasible_fit"
        else:
            model, _, down, up = build_model(panel, scenario, fit_count, post_indices)
            lower, upper = model.gap_range(cap)
            result = model.breakdown(cap, down, up)
            status, radius = result.status, result.radius
        rows.append({
            "scenario": scenario_id, "label": scenario.label, "fit_error": error,
            "status": status, "radius": radius, "lower": lower, "upper": upper,
        })
    return {"anchor": ANCHOR, "cap": cap, "rows": rows}


def victoria_volatility(panel: Panel, fit_count: int, radius: float) -> Record:
    index = panel.values[:fit_count, panel.cities.index("Victoria")]
    changes = 100 * np.log(index[2:] / index[:-2])
    change_sizes = np.abs(changes)
    log_index = 100 * np.log(index)
    pair_means = (log_index[:-1] + log_index[1:]) / 2
    pair_differences = pair_means[2:] - pair_means[:-2]
    return {
        "count": len(changes), "median": float(np.median(change_sizes)),
        "quantile_90": float(np.quantile(change_sizes, 0.90)),
        "max": float(change_sizes.max()), "at_least_default": int(np.sum(change_sizes >= radius - EPS)),
        "at_most_negative_default": int(np.sum(changes <= -radius + EPS)),
        "consecutive_pair_means": {
            "count": len(pair_differences), "median": float(np.median(np.abs(pair_differences))),
            "at_least_default": int(np.sum(np.abs(pair_differences) >= radius - EPS)),
            "at_most_negative_default": int(np.sum(pair_differences <= -radius + EPS)),
        },
        "series": [
            {"start": start, "end": end, "change": float(change), "absolute_change": float(abs(change))}
            for start, end, change in zip(panel.months, panel.months[2:fit_count], changes)
        ],
    }


def leave_one_out(panel: Panel, fit_count: int, post_indices: list[int], fit_limit: float) -> list[Record]:
    rows = []
    for city in panel.cities:
        if city == TREATED:
            continue
        scenario = Scenario(f"{city} omitted", ("Victoria",), omit=city)
        model, _, down, up = build_model(panel, scenario, fit_count, post_indices)
        error, weights = model.fit()
        zero_tolerance, minimum_slack = zero_slack(model, error)
        point = model.breakdown(error + DEFAULT_SLACK, down, up)
        common = model.breakdown(fit_limit, down, up) if error <= fit_limit + EPS else None
        rows.append({
            "donor": city, "fit_error": error, "fit_gap": model.gap(weights),
            "zero_slack": minimum_slack, "zero_tolerance": zero_tolerance,
            "radius": point.radius, "status": point.status,
            "common_fit_limit": fit_limit, "common_radius": None if common is None else common.radius,
            "common_status": "infeasible_fit" if common is None else common.status,
        })
    return rows


def analyze() -> Record:
    panel = read_panel()
    fit_count = panel.months.index(FIT_END) + 1
    post_indices = [panel.months.index(month) for month in POST]
    scenarios = empirical_scenarios(panel, fit_count, post_indices)
    primary = scenarios[DEFAULT]
    point = primary["frontier"][SLACK_GRID.index(DEFAULT_SLACK)]
    fit_gap = primary["fit_gap"]
    fixed_exposure = primary["fit_weights"].get("Victoria", 0)
    holdout_results = holdout(panel, fit_count, post_indices, fit_gap, point["lower"])
    placebo_results = placebos(panel, fit_count, fit_gap, point["radius"], primary["zero_slack"])
    blocked = blocked_calibration(panel, fit_count, post_indices)
    stress_cols = [panel.cities.index(donor) for donor in STRESS_DONORS]
    return {
        "meta": {
            "treated": TREATED, "fit_start": panel.months[0], "fit_end": FIT_END, "fit_months": fit_count,
            "post_months": list(POST), "donors": [city for city in panel.cities if city != TREATED],
            "unit": "log points (100 × natural log)", "default_scenario": DEFAULT,
            "default_slack": DEFAULT_SLACK, "panel_sha256": PANEL_SHA256,
            "source": "Statistics Canada, New housing price index (2007=100), table 18-10-0052-01",
        },
        "scenarios": scenarios,
        "diagnostics": {
            "holdout": holdout_results,
            "victoria_volatility": victoria_volatility(panel, fit_count, point["radius"]),
            "placebos": placebo_results,
            "blocked_calibration": blocked,
            "spatial_calibration": spatial_calibration(panel, fit_count, blocked),
            "monthly_policy_window": monthly_policy_window(panel, fit_count, post_indices, primary),
            "leave_one_out": leave_one_out(panel, fit_count, post_indices, point["tolerance"]),
            "counterfactual_error": counterfactual_error(
                panel, fit_count, post_indices, primary, placebo_results["fit_gap_abs_median"],
                holdout_results["two_month"]["median_absolute"],
            ),
        },
        "comparisons": {
            "fixed_weight": {
                "gap": fit_gap, "exposure": fixed_exposure,
                "radius": fit_gap / fixed_exposure,
                "lower": fit_gap - point["radius"] * fixed_exposure, "upper": fit_gap,
            },
            "weights_only": {"lower": point["lower"], "upper": point["upper"]},
            "joint": {"lower": point["lower_at_radius"], "upper": point["upper_at_radius"]},
            "common_fit_cap": common_fit_cap(panel, fit_count, post_indices, scenarios, point["tolerance"]),
            "weight_quantifiers": weight_quantifier_comparison(
                panel, fit_count, post_indices, point, blocked["error_budget"],
            ),
        },
        "simulation": simulate(),
        "stress_simulation": simulate_stress(panel.log_outcomes(ANCHOR)[:fit_count, stress_cols]),
    }


def write_csv(filename: str, rows: list[Record]) -> None:
    with (OUTPUT / filename).open("w", encoding="utf-8", newline="") as file:
        # Rows of one table may carry different fields. Keep first-seen order.
        fields = list(dict.fromkeys(name for row in rows for name in row))
        writer = csv.DictWriter(file, fieldnames=fields, restval="", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_results(results: Record) -> None:
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    frontier_rows = []
    weights_rows = []
    scenario_rows = []
    for scenario, data in results["scenarios"].items():
        point = data["frontier"][SLACK_GRID.index(DEFAULT_SLACK)]
        scenario_rows.append({
            "scenario": scenario, "label": data["label"], "anchor": data["anchor"],
            "fit_error": data["fit_error"], "fit_gap": data["fit_gap"], "zero_slack": data["zero_slack"],
            **{key: value for key, value in point.items() if key not in {"weights", "spillover"}},
        })
        for point in data["frontier"]:
            frontier_rows.append({"scenario": scenario, **{
                key: value for key, value in point.items() if key not in {"weights", "spillover"}
            }})
            if point["weights"] is not None:
                market_names = sorted(point["weights"].keys() | point["spillover"].keys())
                weights_rows.extend({
                    "scenario": scenario, "slack": point["slack"], "donor": city,
                    "weight": point["weights"].get(city, 0), "spillover": point["spillover"].get(city, 0),
                } for city in market_names)
    write_csv("frontier.csv", frontier_rows)
    write_csv("weights.csv", weights_rows)
    write_csv("scenarios.csv", scenario_rows)
    write_csv("placebos.csv", results["diagnostics"]["placebos"]["rows"])
    write_csv("fit_slack_calibration.csv", results["diagnostics"]["placebos"]["fit_slack_calibration"])
    write_csv("holdout_two_month.csv", results["diagnostics"]["holdout"]["two_month"]["rows"])
    blocked = results["diagnostics"]["blocked_calibration"]
    write_csv("blocked_calibration.csv", [
        {**row, "covered": row.get("covered")} for row in blocked["rows"]
    ])
    write_csv("policy_window.csv", [blocked["policy"]])
    spatial = results["diagnostics"]["spatial_calibration"]
    write_csv("spatial_calibration.csv", [{**row, "covered": row.get("covered")} for row in spatial["rows"]])
    write_csv("spatial_calibration_markets.csv", spatial["markets"])
    write_csv("spatial_fixed_anchor.csv", spatial["fixed_anchor_p90"]["rows"])
    write_csv("spatial_fixed_anchor_references.csv", spatial["fixed_anchor_p90"]["references"])
    write_csv("monthly_policy_window.csv", [
        {key: value for key, value in row.items() if key not in {"weights", "spillover"}}
        for row in results["diagnostics"]["monthly_policy_window"]["rows"]
    ])
    counterfactual = results["diagnostics"]["counterfactual_error"]
    write_csv("counterfactual_error.csv", [
        {key: value for key, value in row.items() if key not in {"weights", "spillover"}}
        for row in counterfactual["rows"]
    ])
    write_csv("counterfactual_error_frontier.csv", [
        {"budget": curve["budget"], "zero_slack": curve["zero_slack"], **row}
        for curve in counterfactual["slices"] for row in curve["frontier"]
    ])
    write_csv("common_fit_cap.csv", results["comparisons"]["common_fit_cap"]["rows"])
    write_csv("weight_quantifiers.csv", results["comparisons"]["weight_quantifiers"]["rows"])
    write_csv("victoria_volatility.csv", results["diagnostics"]["victoria_volatility"]["series"])
    write_csv("leave_one_out.csv", results["diagnostics"]["leave_one_out"])
    write_csv("simulation.csv", results["simulation"]["rows"])
    write_csv("stress_simulation.csv", results["stress_simulation"]["rows"])
    write_csv("stress_pairs.csv", results["stress_simulation"]["paired_rows"])
    write_csv("stress_grid.csv", results["stress_simulation"]["grid_rows"])
    write_csv("stress_crossed_grid.csv", results["stress_simulation"]["crossed_grid_rows"])
    write_csv("stress_matched_abstention.csv", results["stress_simulation"]["matched_abstention_rows"])
    write_csv("stress_risk_coverage.csv", results["stress_simulation"]["risk_coverage_rows"])
    write_csv("stress_risk_coverage_disjoint.csv", results["stress_simulation"]["risk_coverage_disjoint_rows"])


def main() -> None:
    results = analyze()
    write_results(results)
    primary = results["scenarios"][DEFAULT]
    point = primary["frontier"][SLACK_GRID.index(DEFAULT_SLACK)]
    print(f"Panel: {results['meta']['fit_months']} fit months, {primary['donor_count']} donors")
    print(f"Minimax pre-fit error {primary['fit_error']:.6f}, observed gap {primary['fit_gap']:+.6f}")
    print(f"Default witness: gap {point['gap']:+.6f}, correction {point['correction']:+.6f}, radius {point['radius']:.6f}")
    print(f"Zero without spillover at slack {primary['zero_slack']:.6f}")
    print(f"Exported {len(SCENARIOS)} scenarios and {results['diagnostics']['placebos']['count']} placebo windows")
    print(f"Simulation: {results['simulation']['repetitions_per_scenario']} replicates per scenario, seed {results['simulation']['seed']}")
    stress = results["stress_simulation"]
    print(f"Stress simulation: {stress['repetitions_per_scenario']} replicates per scenario, seed {stress['seed']}")


if __name__ == "__main__":
    main()
