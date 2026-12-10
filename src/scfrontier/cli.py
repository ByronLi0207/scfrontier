"""Command line: fit a synthetic control from a panel CSV and report the spillover threshold."""

from __future__ import annotations

import argparse
import csv
import math
import re
from contextlib import suppress
from pathlib import Path
from typing import Iterator, Sequence, TextIO

import numpy as np

from .frontier import SyntheticControl


_GROUPED_NUMBER = re.compile(r"[+-]?[0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")


def _panel_rows(handle: TextIO) -> Iterator[tuple[int, list[str]]]:
    reader = csv.reader(handle, strict=True, skipinitialspace=True)
    line = 1
    try:
        for row in reader:
            if row and (len(row) > 1 or row[0].strip()):
                yield line, [cell.strip() for cell in row]
            line = reader.line_num + 1
    except csv.Error as error:
        raise ValueError(f"line {line}: invalid CSV ({error})") from error


def _panel_value(cell: str, line: int, column: int, unit: str) -> float:
    location = f"line {line}, column {column} ({unit!r})"
    if "," in cell:
        if not _GROUPED_NUMBER.fullmatch(cell):
            raise ValueError(f"{location}: invalid thousands grouping in {cell!r}")
        cell = cell.replace(",", "")
    try:
        value = float(cell)
    except ValueError as error:
        raise ValueError(f"{location}: expected a number, got {cell!r}") from error
    if not math.isfinite(value):
        raise ValueError(f"{location}: expected a finite number, got {cell!r}")
    return value


def read_panel(path: Path) -> tuple[list[str], list[str], np.ndarray]:
    """Return period labels, unit names and a period-by-unit array."""
    periods: list[str] = []
    seen_periods: set[str] = set()
    values: list[list[float]] = []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = _panel_rows(handle)
        header_line, header = next(rows, (1, []))
        if len(header) < 3:
            raise ValueError(f"line {header_line}, column {len(header) + 1}: "
                             "expected a header with a period column and at least two unit columns")
        units = header[1:]
        seen_units: set[str] = set()
        for column, name in enumerate(units, start=2):
            if not name:
                raise ValueError(f"line {header_line}, column {column}: missing unit name")
            if name in seen_units:
                raise ValueError(f"line {header_line}, column {column}: duplicate unit name {name!r}")
            seen_units.add(name)

        for line, row in rows:
            if len(row) < len(header):
                raise ValueError(f"line {line}, column {len(row) + 1} ({header[len(row)]!r}): missing field")
            if len(row) > len(header):
                raise ValueError(f"line {line}, column {len(header) + 1}: unexpected field. "
                                 "Quote numbers that contain commas.")
            period = row[0]
            if not period:
                raise ValueError(f"line {line}, column 1: missing period label")
            if period in seen_periods:
                raise ValueError(f"line {line}, column 1: duplicate period label {period!r}")
            periods.append(period)
            seen_periods.add(period)
            values.append([_panel_value(cell, line, column, unit)
                           for column, (unit, cell) in enumerate(zip(units, row[1:]), start=2)])

    if not periods:
        raise ValueError(f"line {header_line + 1}, column 1: expected at least one data row")
    return periods, units, np.array(values)


def _index(labels: list[str], label: str, kind: str) -> int:
    if label in labels:
        return labels.index(label)
    if kind in ("unit", "donor"):
        folded = label.casefold()
        matches = [i for i, name in enumerate(labels) if name.casefold() == folded]
        if len(matches) == 1:
            return matches[0]
        if matches:
            choices = ", ".join(repr(labels[i]) for i in matches)
            raise ValueError(f"{kind} {label!r} is ambiguous. Use an exact column name: {choices}")
        raise ValueError(f"{kind} {label!r} is not in the panel header")
    raise ValueError(f"{kind} {label!r} is not in the panel")


def _exposure(names: Sequence[str] | None, donors: list[str], everyone: bool) -> np.ndarray:
    if names is None:
        return np.ones(len(donors)) if everyone else np.zeros(len(donors))
    exposure = np.zeros(len(donors))
    for name in names:
        exposure[_index(donors, name, "donor")] = 1.0
    return exposure


def _write_series(
    path: Path, periods: list[str], observed: np.ndarray, donor_values: np.ndarray,
    weights: np.ndarray, fit_count: int, post: set[int],
) -> None:
    shares = weights / math.fsum(weights)
    with np.errstate(over="ignore", invalid="ignore"):
        synthetic = np.einsum("ij,j->i", donor_values, shares)
        # Center before weighting to retain small gaps on large outcome levels.
        gaps = np.einsum("ij,j->i", observed[:, None] - donor_values, shares)
    for i, (level, gap) in enumerate(zip(synthetic, gaps)):
        if not math.isfinite(level) or not math.isfinite(gap):
            raise ValueError(f"period {periods[i]!r}: fitted series exceeds floating-point range")

    handle = path.open("x", newline="", encoding="utf-8")
    try:
        with handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(("period", "phase", "treated", "synthetic", "gap"))
            for i, period in enumerate(periods):
                phase = "fit" if i < fit_count else "post" if i in post else "unused"
                writer.writerow((period, phase, observed[i], synthetic[i], gaps[i]))
    except OSError:
        with suppress(OSError):
            path.unlink()
        raise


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
    parser.add_argument("--export-series", type=Path, metavar="PATH",
                        help="write the best-fit treated and synthetic series to a new CSV file")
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
        if args.export_series is not None and len(set(post)) != len(post):
            raise ValueError("list each --post period once when using --export-series")
        if not math.isfinite(args.slack) or args.slack < 0:
            raise ValueError("--slack must be zero or positive")
        columns = [i for i in range(len(units)) if i != treated]
        donors = [units[i] for i in columns]
        everyone = args.decline is None and args.rise is None
        down = _exposure(args.decline, donors, everyone)
        up = _exposure(args.rise, donors, everyone)

        outcome = values[post].mean(axis=0)
        model = SyntheticControl(values[:fit_count, treated], values[:fit_count][:, columns],
                                 outcome[treated], outcome[columns])
        best_error, weights = model.fit()
        low, high = model.gap_range(best_error + args.slack)
        result = model.breakdown(best_error + args.slack, lower_exposure=down, upper_exposure=up)
        if args.export_series is not None:
            _write_series(args.export_series, periods, values[:, treated], values[:, columns],
                          weights, fit_count, set(post))
    except (ValueError, OSError) as error:
        parser.error(str(error))

    def named(vector: np.ndarray, digits: int = 3) -> str:
        parts = [(donors[i], vector[i]) for i in np.argsort(-np.abs(vector)) if abs(vector[i]) >= 0.0005]
        return ", ".join(f"{name} {value:.{digits}f}" for name, value in parts) or "none"

    print(f"Treated unit: {units[treated]}; {len(donors)} donors")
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
    if args.export_series is not None:
        print(f"Wrote fitted series to {args.export_series}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
