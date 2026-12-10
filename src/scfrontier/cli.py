"""Command line: fit a synthetic control from a panel CSV and report the spillover threshold."""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path
from typing import Sequence

import numpy as np

from .frontier import SyntheticControl


def read_panel(path: Path) -> tuple[list[str], list[str], np.ndarray]:
    """Return period labels, unit names and a period-by-unit array."""
    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.reader(handle))
    if len(rows) < 2 or len(rows[0]) < 3:
        raise ValueError("the panel needs a header row, a period column and at least two unit columns")
    units = [name.strip() for name in rows[0][1:]]
    if len(set(units)) != len(units):
        raise ValueError("unit names in the header must be unique")
    periods = [row[0].strip() for row in rows[1:]]
    if len(set(periods)) != len(periods):
        raise ValueError("period labels in the first column must be unique")
    try:
        values = np.array([[float(cell) for cell in row[1:]] for row in rows[1:]])
    except ValueError as error:
        raise ValueError("every value after the first column must be a number") from error
    if values.shape != (len(periods), len(units)) or not np.isfinite(values).all():
        raise ValueError("the panel must be complete, with one finite value per period and unit")
    return periods, units, values


def _index(labels: list[str], label: str, kind: str) -> int:
    if label not in labels:
        raise ValueError(f"{kind} {label!r} is not in the panel")
    return labels.index(label)


def _exposure(names: Sequence[str] | None, donors: list[str], everyone: bool) -> np.ndarray:
    if names is None:
        return np.ones(len(donors)) if everyone else np.zeros(len(donors))
    exposure = np.zeros(len(donors))
    for name in names:
        exposure[_index(donors, name, "donor")] = 1.0
    return exposure


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="scfrontier",
        description="Fit a synthetic control from a panel CSV and report how much spillover "
                    "onto the donors would be needed to bring the estimated gap to zero.",
    )
    parser.add_argument("panel", type=Path,
                        help="CSV with period labels in the first column and one column per unit")
    parser.add_argument("--treated", required=True, help="name of the treated unit's column")
    parser.add_argument("--fit-end", required=True, help="last period used to fit the weights")
    parser.add_argument("--post", required=True, nargs="+",
                        help="one or more post-treatment periods; the outcome is their mean")
    parser.add_argument("--log-index", metavar="PERIOD",
                        help="use 100 x log(value / value in PERIOD) as the outcome")
    parser.add_argument("--slack", type=float, default=0.0,
                        help="extra pre-period error allowed beyond the best fit (default 0)")
    parser.add_argument("--decline", nargs="+", metavar="DONOR",
                        help="donors the treatment may have pushed down")
    parser.add_argument("--rise", nargs="+", metavar="DONOR",
                        help="donors the treatment may have pushed up")
    args = parser.parse_args(argv)

    try:
        periods, units, values = read_panel(args.panel)
        if args.log_index is not None:
            if (values <= 0).any():
                raise ValueError("--log-index needs strictly positive values")
            values = 100 * np.log(values / values[_index(periods, args.log_index, "period")])
        treated = _index(units, args.treated, "unit")
        fit_count = _index(periods, args.fit_end, "period") + 1
        post = [_index(periods, label, "period") for label in args.post]
        if min(post) < fit_count:
            raise ValueError("post periods must come after --fit-end")
        if not math.isfinite(args.slack) or args.slack < 0:
            raise ValueError("--slack must be zero or positive")
        donors = [name for name in units if name != args.treated]
        columns = [units.index(name) for name in donors]
        everyone = args.decline is None and args.rise is None
        down = _exposure(args.decline, donors, everyone)
        up = _exposure(args.rise, donors, everyone)

        outcome = values[post].mean(axis=0)
        model = SyntheticControl(values[:fit_count, treated], values[:fit_count][:, columns],
                                 outcome[treated], outcome[columns])
        best_error, weights = model.fit()
        low, high = model.gap_range(best_error + args.slack)
        result = model.breakdown(best_error + args.slack, lower_exposure=down, upper_exposure=up)
    except (ValueError, OSError) as error:
        parser.error(str(error))

    def named(vector: np.ndarray, digits: int = 3) -> str:
        parts = [(donors[i], vector[i]) for i in np.argsort(-np.abs(vector)) if abs(vector[i]) >= 0.0005]
        return ", ".join(f"{name} {value:.{digits}f}" for name, value in parts) or "none"

    print(f"Treated unit: {args.treated}; {len(donors)} donors")
    print(f"Fit periods: {periods[0]} to {periods[fit_count - 1]} ({fit_count}); "
          f"outcome: mean of {', '.join(args.post)}")
    if args.log_index is not None:
        print(f"Values are 100 x log(value / value in {args.log_index})")
    print()
    print(f"Best fit, largest pre-period error: {best_error:.3f}")
    print(f"Gap at the best fit (treated minus synthetic): {model.gap(weights):+.3f}")
    print(f"Weights: {named(weights)}")
    if args.slack > 0:
        print(f"With {args.slack:g} more pre-period error allowed, the gap ranges from {low:+.3f} to {high:+.3f}")
    print()
    if result.status == "zero":
        print("A gap of zero is already within that range, so no spillover is needed to explain the gap.")
    elif result.status == "finite":
        print(f"Smallest spillover that brings the gap to zero: {result.radius:.3f}")
        used = np.where(result.weights >= 0.0005, result.spillover, 0.0)
        print(f"  at weights: {named(result.weights)}")
        print(f"  shift in those donors' outcomes: {named(used)}")
    else:
        print("No spillover in the allowed directions brings the gap to zero.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
