"""Regenerate the figures and the browser's numeric inputs from the analysis."""

from datetime import date
import json
import os
from pathlib import Path
import re
from typing import Any
from urllib.parse import quote, unquote, urlsplit, urlunsplit


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
VALIDATION = ROOT / "validation"
SOURCE = "validation/results.json · Statistics Canada table 18-10-0052-01"
CREDIT = "ByronLi0207/scfrontier"
MARKDOWN_DESTINATION = re.compile(r"(?<=\]\()([^\s()]+)(?=\))")
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".cache" / "matplotlib"))

from figure_style import COLORS, SANS, SERIF, finish, new_figure, style_axes
from matplotlib import pyplot as plt
from PIL import Image, ImageDraw
from risk_coverage_figure import risk_coverage_figure


def signed(number: float, decimals: int = 3) -> str:
    """Use a proper minus sign and suppress signed display zero."""
    magnitude = f"{abs(number):.{decimals}f}"
    if float(magnitude) == 0.0:
        return magnitude
    return ("−" if number < 0 else "+") + magnitude


def frontier_figure(study: dict[str, Any]) -> None:
    """Draw the Victoria-decline frontier under three fixed prediction error caps."""
    meta = study["meta"]
    delta = meta["default_slack"]
    errors = study["diagnostics"]["counterfactual_error"]
    slices = errors["slices"]
    reference = [next(point for point in row["frontier"] if point["slack"] == delta) for row in slices]
    radius = reference[0]["radius"]
    title = f"A {radius:.2f}-log-point decline in Victoria can erase Vancouver’s price gap."
    figure, axis = new_figure(
        title,
        "Smallest Victoria decline that admits a zero gap, by extra pre-tax fit error. "
        "Vancouver new-home prices, August–September 2016.",
        height_px=960,
        title_chars=57,
        subtitle_chars=82,
    )
    style_axes(axis, grid_axis="y")
    axis.axhline(0, color=COLORS["muted"], linewidth=0.6)
    last = slices[0]["frontier"][-1]["slack"]
    max_radius = max(point["radius"] for point in slices[0]["frontier"] if point["radius"] is not None)
    axis.vlines(delta, 0, radius, color=COLORS["neutral"], linewidth=0.9, linestyles="dashed")
    styles = (
        (COLORS["main"], "-", "o"),
        (COLORS["dek"], "--", "s"),
        (COLORS["ink"], ":", "D"),
    )
    # The key sits in the empty upper right and doubles as the table of
    # thresholds at the reference fit allowance.
    key_x, key_y, key_step = 0.47 * last, 0.92 * max_radius, 0.105 * max_radius
    value_x = key_x + 0.40 * last
    axis.text(key_x, key_y, "Prediction error cap", fontsize=9.5, fontfamily=SANS,
              color=COLORS["muted"], va="center")
    axis.text(value_x, key_y, f"Decline at +{delta:.2f}", fontsize=9.5, fontfamily=SANS,
              color=COLORS["muted"], va="center", ha="right")
    for index, (row, point, (color, linestyle, marker)) in enumerate(zip(slices, reference, styles, strict=True)):
        crossing = row["zero_slack"]
        coordinates = [(item["slack"], item["radius"]) for item in row["frontier"]
                       if crossing is None or item["slack"] < crossing]
        if crossing is not None:
            coordinates.append((crossing, 0))
        x, y = zip(*coordinates, strict=True)
        axis.plot(x, y, color=color, linestyle=linestyle, linewidth=2.2)
        value = point["radius"]
        axis.scatter([delta], [value], color=color, marker=marker, s=27, zorder=4)
        cap = f"±{row['budget']:.3f}" if row["budget"] else "none"
        label = f"{value:.2f}" if value else "0"
        axis.text(delta + 0.011, value + 0.035 * max_radius, label, color=color, va="center",
                  fontsize=11.5, fontfamily=SANS, fontweight="bold")
        line_y = key_y - (index + 1.1) * key_step
        axis.plot([key_x, key_x + 0.075 * last], [line_y, line_y], color=color, linestyle=linestyle,
                  linewidth=2.2, solid_capstyle="butt")
        axis.text(key_x + 0.095 * last, line_y, cap, fontsize=11.5, fontfamily=SANS, color=COLORS["ink"],
                  va="center")
        axis.text(value_x, line_y, label, fontsize=11.5, fontfamily=SANS, fontweight="bold", color=color,
                  va="center", ha="right")
    axis.set_xlim(-0.005, last + 0.015)
    axis.set_ylim(-0.09, max_radius * 1.06)
    axis.set_xlabel("Extra pre-tax fit error (log points)", fontsize=10.5, fontfamily=SANS, color=COLORS["dek"])
    axis.set_ylabel("Victoria decline (log points)", fontsize=10.5, fontfamily=SANS, color=COLORS["dek"])
    position = axis.get_position()
    axis.set_position([position.x0, 0.25, position.width, position.y1 - 0.25])
    note = "The caps bound Vancouver prediction error. The decline is relative to Victoria’s no-tax index."
    finish(figure, note, SOURCE, CREDIT,
           DOCS / "frontier.png", footer_size=9.8)


def cover_figure(study: dict[str, Any]) -> None:
    """Show the separate and joint changes in the smallest attainable gap."""
    comparison = study["comparisons"]
    meta = study["meta"]
    frontier = study["scenarios"][meta["default_scenario"]]["frontier"]
    point = next(row for row in frontier if row["slack"] == meta["default_slack"])
    keys = ("fixed_weight", "weights_only", "joint")
    labels = ("Spillover with fixed weights", "Flexible weights with zero spillover", "Flexible weights with spillover")
    lower = [comparison[key]["lower"] for key in keys]
    # The comparison at the exact threshold certifies this endpoint as zero.
    if abs(lower[-1]) < 1e-9:
        lower[-1] = 0.0
    figure = plt.figure(figsize=(8, 5), dpi=200, facecolor="white")
    figure.text(0.07, 0.94,
                f"Vancouver’s price gap falls from {lower[0]:.2f} to zero when\n"
                "donor weights and a Victoria decline move together.",
                fontfamily=SANS, fontsize=18.5, fontweight="bold", va="top", color=COLORS["ink"])
    figure.text(0.07, 0.785,
                "Smallest attainable gap in log points, August–September 2016, with "
                f"+{point['slack']:.2f} extra\npre-tax fit error and a Victoria decline of up to "
                f"{point['radius']:.3f} log points.",
                fontfamily=SERIF, fontstyle="italic", fontsize=12.5, va="top", color=COLORS["dek"],
                linespacing=1.3)

    axis = figure.add_axes([0.07, 0.23, 0.85, 0.42])
    style_axes(axis, grid_axis=None)
    positions = range(len(labels))
    axis.barh(positions, lower, height=0.37, color=[COLORS["neutral"], COLORS["neutral"], COLORS["main"]])
    axis.scatter([lower[-1]], [len(labels) - 1], s=75, color=COLORS["main"], zorder=3, clip_on=False)
    axis.set_ylim(len(labels) - 0.56, -0.62)
    axis.set_yticks([])
    axis.set_xticks([])
    axis.set_xlim(-0.005, max(lower) + 0.18)
    for index, (label, value) in enumerate(zip(labels, lower, strict=True)):
        axis.text(0, index - 0.27, label, va="bottom", fontfamily=SANS, fontsize=12.5, color=COLORS["ink"])
        axis.text(value + 0.033, index, f"{value:.3f}" if value else "0", va="center", fontfamily=SANS,
                  fontsize=15, fontweight="bold", color=COLORS["main"] if not value else COLORS["ink"])

    figure.text(0.07, 0.165, "Note: The comparison assumes zero counterfactual prediction error.",
                fontfamily=SANS, fontsize=11, color=COLORS["dek"])
    figure.text(0.07, 0.115, "Source: validation/results.json · Statistics Canada table 18-10-0052-01",
                fontfamily=SANS, fontsize=11, color=COLORS["dek"])
    figure.text(0.07, 0.055, CREDIT, fontfamily=SANS, fontsize=11, fontweight="bold", color=COLORS["ink"])
    figure.savefig(DOCS / "cover.png", facecolor="white")
    plt.close(figure)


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


def sign_grid_figure(stress: dict[str, Any]) -> None:
    """Display joint correct, wrong and abstaining decisions for the near-zero effects."""
    from matplotlib.ticker import PercentFormatter

    effects = (0.10, -0.10)
    rows = {
        (row["true_effect"], row["assumed_radius"], row["drift_share"]): row
        for row in stress["grid_rows"] if row["method"] == "joint" and row["true_effect"] in effects
    }
    budgets = sorted({key[1] for key in rows})
    drifts = sorted({key[2] for key in rows})
    figure, axes = plt.subplots(len(effects), len(budgets), figsize=(8, 5.4), dpi=200, sharex=True, sharey=True)
    figure.subplots_adjust(left=0.135, right=0.94, bottom=0.25, top=0.77, wspace=0.25, hspace=0.31)
    figure.text(0.07, 0.93, "Larger spillover caps trade sign decisions for abstention.",
                fontsize=16, fontfamily=SANS, fontweight="bold", color=COLORS["ink"], va="top")
    figure.text(0.07, 0.855,
                f"Joint range at true effects ±0.10 log points. {stress['repetitions_per_scenario']:,} runs per cell.",
                fontsize=10.5, fontfamily=SANS, color=COLORS["dek"], va="top")
    series = (
        ("correct_sign", "Correct sign", COLORS["main"]),
        ("incorrect_sign", "Wrong sign", COLORS["contrast"]),
        ("abstain", "Abstention", COLORS["neutral"]),
    )
    x = range(len(drifts))
    for row_index, effect in enumerate(effects):
        for col_index, budget in enumerate(budgets):
            axis = axes[row_index, col_index]
            style_axes(axis, grid_axis="y")
            bottom = [0.0] * len(drifts)
            for key, label, color in series:
                values = [rows[effect, budget, drift][key] for drift in drifts]
                axis.bar(x, values, bottom=bottom, width=0.55, color=color, label=label)
                bottom = [a + b for a, b in zip(bottom, values, strict=True)]
            if row_index == 0:
                axis.set_title(f"Cap {budget:.2f}", fontfamily=SANS, fontsize=11)
            if col_index == 0:
                axis.set_ylabel(f"True {signed(effect, 2)}", fontfamily=SANS, fontsize=10)
            axis.set_ylim(0, 1)
            axis.set_yticks([0, 0.5, 1])
            axis.yaxis.set_major_formatter(PercentFormatter(1.0))
            axis.set_xticks(list(x), [f"{drift:.0%}" for drift in drifts])
    handles, labels = axes[0, 0].get_legend_handles_labels()
    figure.legend(handles, labels, loc="lower center", bbox_to_anchor=(0.5, 0.115), ncols=3, frameon=False)
    figure.text(0.535, 0.188, "Share of weight shifted in the post-period", ha="center", fontfamily=SANS, fontsize=11)
    figure.text(0.07, 0.083, "Source: validation/stress_grid.csv · Full grid includes all three methods.",
                fontfamily=SANS, fontsize=10, color=COLORS["dek"])
    figure.text(0.07, 0.046, CREDIT, fontfamily=SANS, fontsize=10, fontweight="bold", color=COLORS["ink"])
    figure.savefig(VALIDATION / "sign_grid.png", facecolor="white")
    plt.close(figure)


def update_readme(study: dict[str, Any]) -> None:
    """Keep reported empirical numbers tied to the same inputs as the demo."""
    meta = study["meta"]
    scenario = study["scenarios"][meta["default_scenario"]]
    index = next(i for i, row in enumerate(scenario["frontier"]) if abs(row["slack"] - meta["default_slack"]) < 1e-10)
    point = scenario["frontier"][index]
    drop = abs(point["spillover"]["Victoria"])
    diag = study["diagnostics"]
    error = diag["counterfactual_error"]
    summary = (
        "scfrontier computes how much signed donor spillover could erase a synthetic-control gap. "
        f"For Vancouver’s August–September 2016 new-home prices, the minimum Victoria decline is about **{drop:.2f} log points** "
        f"at **{point['slack']:.2f} extra log points** of pre-tax fit error if the corrected comparison exactly predicts no-tax Vancouver prices. "
        f"At the same fit allowance, the threshold falls to zero with a symmetric prediction error cap of about {error['zero_spillover_budget']:.3f} log points. "
        "Open `docs/index.html` and move the fit slider to inspect the exact comparison weights and the gap they offset."
    )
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
            f"matched or exceeded the observed best-fit gap of {signed(scenario['fit_gap'])} log points. "
            f"They ranged from {signed(holdout['min'])} "
            f"to {signed(holdout['max'])} log points."
        )
        common = comparison["common_fit_cap"]
        omitted = next(row for row in common["rows"] if row["scenario"] == "victoria_excluded")
        extrapolation = (
            f"\n\nAt the common absolute pre-tax cap of {common['cap']:.3f} log points, removing Victoria "
            f"leaves no feasible weights because the best remaining fit error is {omitted['fit_error']:.3f}. "
            f"At the default fit allowance, a post-window counterfactual error budget of about "
            f"{error['zero_spillover_budget']:.3f} log points is the threshold for reaching zero without donor spillover. "
            f"The median absolute rolling two-month gap was {placebo['fit_gap_abs_median']:.3f}. "
            "The rolling gaps are descriptive benchmarks for extrapolation. "
            "[Fit and residual comparisons](validation/README.md)."
        )
        if block := diag.get("blocked_calibration"):
            extrapolation += (
                f" The equal-length pre-tax backtest put {block['backtest_covered']} of {block['backtest_count']} subsequent "
                f"forecast errors within the frozen {block['error_budget']:.3f}-log-point budget."
            )
        if monthly := diag.get("monthly_policy_window"):
            month_radii = [
                f"{date.fromisoformat(row['month'] + '-01'):%B} ({format_radius(row['radius'])})"
                for row in monthly["rows"]
            ]
            extrapolation += " The month-specific thresholds using the same fit allowance were " + " and ".join(month_radii) + "."
        if spatial := diag.get("spatial_calibration"):
            dominant = spatial["dominant_budget_market"]
            budget = next(row["own_budget"] for row in spatial["markets"] if row["market"] == dominant)
            frozen = spatial["fixed_anchor_p90"]
            extrapolation += (
                f"\n\nThe largest early budget from other markets covered {spatial['leave_city_out_covered']} of "
                f"{spatial['backtest_count']} late windows. {dominant} supplied the {budget:.3f}-log-point budget for "
                f"{spatial['dominant_budget_peer_count']} of {spatial['market_count']} comparison markets. "
                f"Excluding its budget leaves {spatial['leave_city_out_excluding_dominant_covered']} of "
                f"{spatial['backtest_count']} covered. With a fixed January 2012 anchor and a 90th-percentile budget "
                f"that excludes the target market from early fits, coverage is {frozen['covered']} of {frozen['count']} "
                f"in comparison markets and {frozen['vancouver_covered']} of {frozen['vancouver_count']} in Vancouver. "
                f"These counts score one best-fit weight vector per window. Scored over every weight vector within "
                f"the default fit allowance, coverage runs from {frozen['covered_all_weights']} to "
                f"{frozen['covered_some_weights']} of {frozen['count']} in comparison markets and from "
                f"{frozen['vancouver_covered_all_weights']} to {frozen['vancouver_covered_some_weights']} of "
                f"{frozen['vancouver_count']} in Vancouver. "
                f"The resulting {frozen['vancouver_budget']:.3f}-log-point budget admits either sign for the "
                "policy-window gap at the default fit allowance."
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
        if stress_simulation.get("grid_rows"):
            stable = next(row for row in stress_simulation["rows"]
                          if row["scenario"] == "stable_positive" and row["method"] == "joint")
            stress_detail += (
                f" With a stable small positive effect, the joint range abstained in {stable['abstain_count']} of "
                f"{stress_simulation['repetitions_per_scenario']} runs. "
                "[Sign decisions and abstention across budgets](validation/sign_grid.png)."
            )
        if crossed := stress_simulation.get("crossed_grid_rows"):
            rows_for_drift = {
                row["drift_target"]: row for row in crossed
                if row["true_effect"] == -0.10 and row["drift_share"] == 0.12
                and row["assumed_radius"] == 0.35 and row["method"] == "joint"
            }
            stress_detail += (
                f" At a true effect of −0.10, 12% drift and a 0.35-log-point cap, the joint analysis made "
                f"{rows_for_drift['Victoria']['correct_sign_count']} correct calls with drift toward Victoria and "
                f"{rows_for_drift['Toronto and Oshawa']['incorrect_sign_count']} wrong calls with drift toward Toronto and Oshawa. "
                "[Crossed drift results](validation/stress-study.md)."
            )
        if risk := stress_simulation.get("risk_coverage_rows"):
            joint = next(row for row in risk if row["method"] == "joint" and row["assumed_radius"] == 0.35
                         and row["target_coverage"] == 0.50)
            stress_detail += (
                "\n\nWith a sign cutoff frozen on independent calibration simulations, the joint method "
                f"called a sign in {joint['evaluation_coverage']:.1%} of held-out cases "
                f"at a 50% target and a 0.35-log-point spillover cap. "
                f"The sign was wrong in {joint['incorrect_sign_count']:,} of {joint['evaluation_call_count']:,} "
                f"calls ({joint['wrong_given_call']:.1%}). [Held-out risk–coverage curves](validation/risk_coverage.png)."
            )

    validation = f"""| Check | Result |
| --- | --- |
| Best minimax fit | {scenario['fit_error']:.3f} log points of pre-tax error and a {signed(scenario['fit_gap'])}-log-point observed gap |
| At +{point['slack']:.2f} extra fit error | No-spillover gaps from {signed(point['lower'])} to {signed(point['upper'])} log points |
| Zero-gap witness | {weights['Victoria']:.2%} Victoria and {weights['Toronto and Oshawa']:.2%} Toronto and Oshawa. Observed gap {signed(point['gap'])}, correction {signed(point['correction'])}, adjusted gap {signed(point['adjusted_gap'])} log points. Pre-tax error {point['pre_error']:.3f} log points. |
| Extra fit error that admits zero without spillover | {scenario['zero_slack']:.3f} log points |
| Last pre-tax year held out | Maximum monthly error {diag['holdout']['holdout_max_error']:.3f} log points.{holdout_detail} |
| Rolling two-month placebos | {placebo['fit_gaps_at_least_actual']} of {placebo['count']} best-fit placebo gaps reached the actual best-fit gap. At +{point['slack']:.2f}, {placebo['zero_no_spillover_at_default']} of {placebo['count']} admitted zero without spillover. Among {placebo['finite_downward']} placebos with finite downward thresholds, {placebo['finite_downward_above_actual']} reached the actual window’s threshold. |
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
    return "infinite" if radius is None else f"≈{radius:.3f} log points"


def publish_derivation() -> None:
    """Publish the derivation and its linked evidence under the standalone site root."""
    method = ROOT / "paper/method.md"
    aliases = {
        ROOT / "tests": ROOT / "tests/test_frontier.py",
        VALIDATION: VALIDATION / "results.json",
    }
    published: dict[Path, Path] = {}

    def publish(source: Path) -> Path:
        if source in published:
            return published[source]
        relative = source.relative_to(ROOT)
        target = DOCS / "method.md" if source == method else DOCS / "evidence" / relative
        if not source.is_file():
            raise ValueError(f"Missing derivation evidence: {relative}")
        published[source] = target
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.suffix != ".md":
            target.write_bytes(source.read_bytes())
            return target

        def local_link(match: re.Match[str]) -> str:
            original = match.group(0)
            link = urlsplit(original)
            if link.scheme or link.netloc or not link.path:
                return original
            linked_source = (source.parent / unquote(link.path)).resolve()
            linked_target = publish(aliases.get(linked_source, linked_source))
            relative_url = Path(os.path.relpath(linked_target, target.parent)).as_posix()
            return urlunsplit(("", "", quote(relative_url), link.query, link.fragment))

        text = MARKDOWN_DESTINATION.sub(local_link, source.read_text(encoding="utf-8"))
        target.write_text(text, encoding="utf-8")
        return target

    publish(method)


def render_favicon() -> None:
    """Draw the zero crossing for the browser tab in two standard icon sizes."""
    image = Image.new("RGBA", (32, 32), "white")
    draw = ImageDraw.Draw(image)
    draw.line([(4, 24), (28, 24)], fill=COLORS["neutral"], width=2)
    draw.line([(6, 7), (12, 14), (19, 20), (24, 24)], fill=COLORS["main"], width=3)
    draw.ellipse((21, 21, 27, 27), fill=COLORS["main"])
    image.save(DOCS / "favicon.ico", sizes=[(16, 16), (32, 32)])


def main() -> None:
    study = json.loads((VALIDATION / "results.json").read_text(encoding="utf-8"))
    payload = json.dumps(study, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    (DOCS / "study-data.js").write_text(f"window.SCFRONTIER_STUDY = {payload};\n", encoding="utf-8")
    frontier_figure(study)
    cover_figure(study)
    placebo_figure(study)
    simulation_figure(study)
    if study.get("stress_simulation", {}).get("grid_rows"):
        sign_grid_figure(study["stress_simulation"])
    if study.get("stress_simulation", {}).get("risk_coverage_rows"):
        risk_coverage_figure(study["stress_simulation"], VALIDATION / "risk_coverage.png")
    render_favicon()
    publish_derivation()
    update_readme(study)
    print("Rendered study data, downloadable method, README results, and figures.")


if __name__ == "__main__":
    main()
