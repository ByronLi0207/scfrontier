"""Plot the independently calibrated sign-call experiment."""

from pathlib import Path
from typing import Any

from figure_style import COLORS, SANS, finish, new_figure, style_axes
from matplotlib.ticker import PercentFormatter


def risk_coverage_figure(stress: dict[str, Any], path: Path) -> None:
    budget = 0.35
    rows = [row for row in stress["risk_coverage_rows"] if row["assumed_radius"] == budget]
    joint = next(row for row in rows if row["method"] == "joint" and row["target_coverage"] == 0.50)
    figure, axis = new_figure(
        f"At a 50% call target, {joint['wrong_given_call']:.1%} of joint calls were wrong.",
        f"Held-out sign calls across {joint['designs']} designs. Victoria spillover cap: {budget:.2f} log points.",
        height_px=1120,
        title_chars=54,
    )
    style_axes(axis, grid_axis="y")
    for method, title, marker, color, label_offset in (
        ("weights_only", "Weights only", "s", COLORS["muted"], (2, 11)),
        ("spillover_only", "Spillover only", "^", COLORS["ink"], (-5, 10)),
        ("joint", "Joint", "o", COLORS["main"], (0, -32)),
    ):
        series = [row for row in rows if row["method"] == method and row["wrong_given_call"] is not None]
        x = [row["evaluation_coverage"] for row in series]
        y = [row["wrong_given_call"] for row in series]
        axis.errorbar(
            x, y, xerr=[row["evaluation_coverage_mcse"] for row in series],
            yerr=[row["wrong_given_call_mcse"] for row in series], color=color,
            linewidth=1.25, marker=marker, markersize=4.5, capsize=2,
        )
        axis.annotate(
            title, (x[-1], y[-1]), xytext=label_offset, textcoords="offset points",
            ha="center", color=color, fontsize=11, fontfamily=SANS,
        )
    axis.set_xlim(0, 0.98)
    axis.set_xticks([0, 0.2, 0.4, 0.6, 0.8])
    axis.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    axis.set_ylim(0.17, 0.285)
    axis.set_yticks([0.18, 0.20, 0.22, 0.24, 0.26, 0.28])
    axis.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    axis.set_xlabel("Intervals with a sign call", fontfamily=SANS, fontsize=11)
    axis.set_ylabel("Wrong signs among calls", fontfamily=SANS, fontsize=11)
    position = axis.get_position()
    axis.set_position([position.x0, 0.235, position.width, position.y1 - 0.235])
    finish(
        figure, "Bars show one paired-draw Monte Carlo standard error.",
        "validation/stress_risk_coverage.csv", "ByronLi0207/scfrontier", path,
        footer_size=11,
    )
