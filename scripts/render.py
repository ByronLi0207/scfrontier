"""Regenerate the figures and the browser's numeric inputs from the analysis."""

from datetime import date
import json
import os
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
VALIDATION = ROOT / "validation"
SOURCE = "validation/results.json · Statistics Canada table 18-10-0052-01"
CREDIT = "ByronLi0207/scfrontier"
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".cache" / "matplotlib"))

from figure_style import COLORS, SANS, finish, new_figure, style_axes


def signed(number: float, decimals: int = 3) -> str:
    """Use a proper minus sign and suppress signed display zero."""
    magnitude = f"{abs(number):.{decimals}f}"
    if float(magnitude) == 0.0:
        return magnitude
    return ("−" if number < 0 else "+") + magnitude


def frontier_figure(study: dict[str, Any], output: Path, *, height: int) -> None:
    """Draw the single-exposure frontier and its two decision points."""
    meta = study["meta"]
    scenario = study["scenarios"][meta["default_scenario"]]
    points = scenario["frontier"]
    default = next(row for row in points if abs(row["slack"] - meta["default_slack"]) < 1e-10)
    radius, delta, zero = default["radius"], default["slack"], scenario["zero_slack"]
    title = f"At +{delta:.2f} extra fit error, a {radius:.2f}-log-point Victoria decline can erase the gap."
    figure, axis = new_figure(
        title,
        "Vancouver’s August–September 2016 new-home price gap. Both axes are in log points.",
        height_px=height,
        title_chars=56,
        subtitle_chars=85,
    )
    style_axes(axis, grid_axis="y")
    coordinates = sorted([(p["slack"], p["radius"]) for p in points] + [(zero, 0)])
    x, y = zip(*coordinates, strict=True)
    axis.plot(x, y, color=COLORS["main"], linewidth=2.2)
    axis.axhline(0, color=COLORS["muted"], linewidth=0.6)
    axis.vlines(delta, 0, radius, color=COLORS["neutral"], linewidth=0.8, linestyles="dashed")
    axis.scatter([delta, zero], [radius, 0], color=[COLORS["main"], COLORS["ink"]], s=22, zorder=4)
    axis.annotate(
        f"{radius:.2f} at +{delta:.2f}",
        (delta, radius), xytext=(11, 12), textcoords="offset points",
        color=COLORS["main"], fontsize=13.5, fontfamily=SANS, fontweight="bold", va="bottom",
    )
    axis.annotate(
        f"Zero spillover\nat +{zero:.3f}",
        (zero, 0), xytext=(0, 16), textcoords="offset points",
        ha="center", va="bottom", color=COLORS["ink"], fontsize=13.5, fontfamily=SANS,
        arrowprops={"arrowstyle": "-", "color": COLORS["neutral"], "linewidth": 0.8},
    )
    axis.set_xlim(-0.005, max(x) + 0.015)
    axis.set_ylim(-0.09, max(y) * 1.06)
    axis.set_xlabel("Extra pre-tax fit error (log points)", fontsize=10, fontfamily=SANS)
    axis.set_ylabel("Victoria decline required (log points)", fontsize=10, fontfamily=SANS)
    position = axis.get_position()
    axis.set_position([position.x0, 0.235, position.width, position.y1 - 0.235])
    finish(figure, "The line connects solved thresholds. Below the exact boundary the gap stays positive.", SOURCE, CREDIT, output)


def placebo_figure(study: dict[str, Any]) -> None:
    """Compare actual and rolling two-month placebo gaps at minimax fits."""
    from matplotlib.dates import DateFormatter, MonthLocator

    actual = study["scenarios"][study["meta"]["default_scenario"]]["fit_gap"]
    placebo = study["diagnostics"]["placebos"]
    dates = [date.fromisoformat(f"{row['start']}-01") for row in placebo["rows"]]
    gaps = [row["fit_gap"] for row in placebo["rows"]]
    title = f"{placebo['fit_gaps_at_least_actual']} of {placebo['count']} placebo gaps reached the actual gap."
    figure, axis = new_figure(title, "Vancouver minus synthetic Vancouver, two-month mean gap in log points", height_px=1080)
    style_axes(axis, grid_axis="y")
    axis.axhline(0, color=COLORS["neutral"], linewidth=0.8)
    axis.axhline(actual, color=COLORS["main"], linewidth=1.1, linestyle="--")
    axis.plot(dates, gaps, ".-", color=COLORS["ink"], linewidth=0.85, markersize=4)
    axis.annotate(
        f"Actual gap {signed(actual, 2)}", (dates[0], actual), xytext=(2, 6),
        textcoords="offset points", ha="left", va="bottom", color=COLORS["main"],
        fontsize=10, fontfamily=SANS,
    )
    axis.xaxis.set_major_locator(MonthLocator(bymonth=(1, 7)))
    axis.xaxis.set_major_formatter(DateFormatter("%b %Y"))
    axis.set_xlabel("First month of the placebo window", fontsize=10, fontfamily=SANS)
    axis.set_ylim(min(0, *gaps) - 0.3, max(actual, *gaps) + 0.4)
    position = axis.get_position()
    axis.set_position([position.x0, 0.22, position.width, position.y1 - 0.22])
    finish(figure, "Fits use data before each overlapping placebo window. The counts are descriptive.", SOURCE, CREDIT, VALIDATION / "placebos.png")


def simulation_figure(study: dict[str, Any]) -> None:
    """Plot empirical truth inclusion by scenario and sensitivity method."""
    simulation = study["simulation"]
    rows = {(row["scenario"], row["method"]): row for row in simulation["rows"]}
    labels = {
        "sparse_null": "Sparse shift, null effect",
        "broad_null": "Broad shifts, null effect",
        "mixed_null": "Mixed shifts, null effect",
        "misspecified_null": "Omitted exposure, null effect",
        "sparse_positive": "Sparse shift, positive effect",
        "clean_positive": "No shifts, positive effect",
    }
    sparse = rows["sparse_null", "joint"]["coverage"]
    title = f"The joint range included the null in {sparse:.0%} of sparse-shift runs."
    figure, axis = new_figure(
        title,
        f"Share of {simulation['repetitions_per_scenario']:,} repetitions containing the true effect, by scenario and method",
        height_px=1170,
    )
    style_axes(axis, grid_axis="x")
    methods = {
        "weights_only": ("Weights only", "o", COLORS["ink"], 0.20),
        "spillover_only": ("Spillover only", "s", COLORS["muted"], 0.00),
        "joint": ("Joint", "D", COLORS["main"], -0.20),
    }
    for method, (label, marker, color, offset) in methods.items():
        centers = [rows[scenario, method]["coverage"] for scenario in labels]
        mcse = [rows[scenario, method]["coverage_mcse"] for scenario in labels]
        positions = [index + offset for index in range(len(labels))]
        axis.errorbar(centers, positions, xerr=mcse, label=label, fmt=marker, color=color, markersize=4.3, linewidth=1)
    axis.set_yticks(range(len(labels)), list(labels.values()), fontfamily=SANS)
    axis.set_xticks([0, 0.25, 0.5, 0.75, 1], ["0%", "25%", "50%", "75%", "100%"], fontfamily=SANS)
    axis.set_xlim(-0.035, 1.04)
    axis.set_ylim(len(labels) - 0.50, -0.55)
    axis.legend(loc="lower left", bbox_to_anchor=(0, -0.16), ncols=3, frameon=False, borderaxespad=0, fontsize=9)
    position = axis.get_position()
    axis.set_position([max(position.x0, 0.27), 0.24, position.x1 - max(position.x0, 0.27), position.y1 - 0.24])
    finish(
        figure, "Bars show one Monte Carlo standard error. Results describe the simulated designs.",
        f"validation/results.json · simulation seed {simulation['seed']}", CREDIT, VALIDATION / "simulation.png",
    )


def update_readme(study: dict[str, Any]) -> None:
    """Keep reported empirical numbers tied to the same inputs as the demo."""
    meta = study["meta"]
    scenario = study["scenarios"][meta["default_scenario"]]
    index = next(i for i, row in enumerate(scenario["frontier"]) if abs(row["slack"] - meta["default_slack"]) < 1e-10)
    point = scenario["frontier"][index]
    drop = abs(point["spillover"]["Victoria"])
    summary = (
        "scfrontier computes how much signed donor spillover could erase a synthetic-control gap. "
        f"For Vancouver’s August–September 2016 new-home prices, allowing **{point['slack']:.2f} extra log points** "
        f"of pre-tax fit error lets a hypothetical **{drop:.2f}-log-point Victoria decline** erase the gap. "
        "Open `docs/index.html` and move the fit slider to inspect the exact comparison weights and the gap they offset."
    )
    diag = study["diagnostics"]
    placebo = diag["placebos"]
    volatility = diag["victoria_volatility"]
    base = study["scenarios"]["base_2007"]["frontier"][index]
    alt = study["scenarios"]["base_2013"]["frontier"][index]
    simulation = study["simulation"]
    rows = simulation["rows"]
    sparse = next(row for row in rows if row["scenario"] == "sparse_null" and row["method"] == "joint")
    missing = next(row for row in rows if row["scenario"] == "misspecified_null" and row["method"] == "joint")
    sparse_summary = next(row for row in simulation["scenario_summary"] if row["scenario"] == "sparse_null")
    clean_summary = next(row for row in simulation["scenario_summary"] if row["scenario"] == "clean_positive")
    weights = point["weights"]
    comparison = study["comparisons"]
    holdout = diag["holdout"].get("two_month")
    holdout_detail = ""
    extrapolation = ""
    if holdout:
        holdout_detail = (
            f" {holdout['at_least_actual_gap']} of {holdout['count']} overlapping two-month gaps "
            f"matched or exceeded the observed gap. They ranged from {signed(holdout['min'])} "
            f"to {signed(holdout['max'])} log points."
        )
        error = diag["counterfactual_error"]
        common = comparison["common_fit_cap"]
        omitted = next(row for row in common["rows"] if row["scenario"] == "victoria_excluded")
        extrapolation = (
            f"\n\nAt the common absolute pre-tax cap of {common['cap']:.3f} log points, removing Victoria "
            f"leaves no feasible weights because the best remaining fit error is {omitted['fit_error']:.3f}. "
            f"At the default fit allowance, an additive post-window counterfactual error of up to "
            f"{error['zero_spillover_budget']:.3f} log points makes zero possible without donor spillover. "
            f"The median absolute rolling two-month gap was {placebo['fit_gap_abs_median']:.3f}. "
            "The rolling gaps are descriptive benchmarks for extrapolation. "
            "[Fit and residual comparisons](validation/README.md)."
        )
    stress_simulation = study.get("stress_simulation")
    stress_detail = ""
    if stress_simulation:
        combined = next(row for row in stress_simulation["rows"]
                        if row["scenario"] == "combined_negative" and row["method"] == "joint")
        stress_detail = (
            "\n\nThe original correctly specified simulations place the true weights and spillover inside "
            "the assumed sets by construction. In the semi-synthetic design with a small negative effect, "
            "post-period weight drift, counterfactual error and an understated spillover cap, the joint "
            f"analysis declared the wrong sign in {combined['incorrect_sign']:.2%} of "
            f"{stress_simulation['repetitions_per_scenario']:,} runs and had mean width "
            f"{combined['mean_interval_width']:.3f} log points. "
            "[Semi-synthetic stress study](validation/stress-study.md)."
        )

    validation = f"""| Check | Result |
| --- | --- |
| Best minimax fit | {scenario['fit_error']:.3f} log points of pre-tax error and a {signed(scenario['fit_gap'])}-log-point observed gap |
| At +{point['slack']:.2f} extra fit error | No-spillover gaps from {signed(point['lower'])} to {signed(point['upper'])} log points |
| Zero-gap witness | {weights['Victoria']:.2%} Victoria and {weights['Toronto and Oshawa']:.2%} Toronto and Oshawa. Observed gap {signed(point['gap'])}, correction {signed(point['correction'])}, adjusted gap {signed(point['adjusted_gap'])} log points. Pre-tax error {point['pre_error']:.3f} log points. |
| Extra fit error that admits zero without spillover | {scenario['zero_slack']:.3f} log points |
| Last pre-tax year held out | Maximum monthly error {diag['holdout']['holdout_max_error']:.3f} log points.{holdout_detail} |
| Rolling two-month placebos | {placebo['fit_gaps_at_least_actual']} of {placebo['count']} best-fit placebo gaps reached the actual best-fit gap. At +{point['slack']:.2f}, {placebo['zero_no_spillover_at_default']} of {placebo['count']} admitted zero without spillover. |
| Victoria’s two-month pre-tax changes | Median absolute change {volatility['median']:.3f} log points. {volatility['at_least_default']} of {volatility['count']} absolute changes reach the default threshold and {volatility['at_most_negative_default']} of {volatility['count']} were declines of that size. |
| Alternative index anchors at +{point['slack']:.2f} | Victoria thresholds {format_radius(base['radius'])} using the published 2007-base index and {format_radius(alt['radius'])} using January 2013 cumulative changes. |

At +{point['slack']:.2f} fit allowance and the exact boundary cap (about {drop:.2f} log points), the lowest gap is {signed(comparison['fixed_weight']['lower'])} log points when only spillover varies around the fixed minimax weights, {signed(comparison['weights_only']['lower'])} when only the weights vary, and {signed(comparison['joint']['lower'])} when both vary. The first two intervals preserve a positive gap and the joint interval permits zero.{extrapolation}

The solver is checked against an exact analytic example and independent low-dimensional enumeration. The simulation uses {simulation['repetitions_per_scenario']:,} repetitions per scenario and seed `{simulation['seed']}`. At the stipulated budgets, the joint range included the true null in {sparse['coverage']:.1%} of sparse-shift runs (MCSE {sparse['coverage_mcse'] * 100:.2f} percentage points) and {missing['coverage']:.1%} of runs with a misspecified exposure set (MCSE {missing['coverage_mcse'] * 100:.2f} percentage points). Only the joint range admitted zero in {sparse_summary['joint_only_erasure']:.1%} of sparse-shift runs. The three methods agreed on whether zero was attainable in {clean_summary['methods_agree']:.1%} of runs with a positive effect and no spillover.{stress_detail}"""

    path = ROOT / "README.md"
    readme = path.read_text(encoding="utf-8")
    for identifier, content in [("study-summary", summary), ("validation-summary", validation)]:
        start = f"<!-- {identifier}:start -->"
        end = f"<!-- {identifier}:end -->"
        prefix, rest = readme.split(start, 1)
        _, suffix = rest.split(end, 1)
        readme = f"{prefix}{start}\n{content}\n{end}{suffix}"
    path.write_text(readme, encoding="utf-8")


def format_radius(radius: float | None) -> str:
    return "infinite" if radius is None else f"{radius:.3f} log points"


def main() -> None:
    study = json.loads((VALIDATION / "results.json").read_text(encoding="utf-8"))
    payload = json.dumps(study, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    (DOCS / "study-data.js").write_text(f"window.SCFRONTIER_STUDY = {payload};\n", encoding="utf-8")
    frontier_figure(study, DOCS / "frontier.png", height=900)
    frontier_figure(study, DOCS / "cover.png", height=1200)
    placebo_figure(study)
    simulation_figure(study)
    update_readme(study)
    print("Rendered study data, README results, frontier, cover, placebo figure, and simulation figure.")


if __name__ == "__main__":
    main()
