"""Command line: fit a synthetic control from a panel CSV and report the spillover threshold."""

from __future__ import annotations

import argparse
import csv
import math
import re
from contextlib import suppress
from decimal import ROUND_CEILING, Decimal, localcontext
from fractions import Fraction
from pathlib import Path
from statistics import mean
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
    if not cell:
        raise ValueError(f"{location}: empty cell. Fill in the missing observation.")
    if "," in cell:
        if not _GROUPED_NUMBER.fullmatch(cell):
            raise ValueError(f"{location}: invalid thousands grouping in {cell!r}. "
                             "Remove commas or use groups of three digits.")
        cell = cell.replace(",", "")
    try:
        value = float(cell)
    except ValueError as error:
        raise ValueError(f"{location}: expected a number, got {cell!r}. "
                         "Enter a number for each unit. Remove metadata columns.") from error
    if not math.isfinite(value):
        raise ValueError(f"{location}: expected a finite number, got {cell!r}")
    return value


def read_panel(path: Path, *, row_lines: list[int] | None = None) -> tuple[list[str], list[str], np.ndarray]:
    """Return panel data and optionally collect the starting line of each data row."""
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
                raise ValueError(f"line {line}, column {len(row) + 1} ({header[len(row)]!r}): missing field. "
                                 "Add the missing observation.")
            if len(row) > len(header):
                raise ValueError(f"line {line}, column {len(header) + 1}: unexpected field. "
                                 "Remove extra fields or quote numbers that contain commas.")
            period = row[0]
            if not period:
                raise ValueError(f"line {line}, column 1: missing period label")
            if period in seen_periods:
                raise ValueError(f"line {line}, column 1: duplicate period label {period!r}")
            periods.append(period)
            seen_periods.add(period)
            values.append([_panel_value(cell, line, column, unit)
                           for column, (unit, cell) in enumerate(zip(units, row[1:]), start=2)])
            if row_lines is not None:
                row_lines.append(line)

    if not periods:
        raise ValueError(f"line {header_line + 1}, column 1: expected at least one data row")
    return periods, units, np.array(values)


def _index(labels: list[str], label: str, kind: str) -> int:
    if label in labels:
        return labels.index(label)
    if kind in ("unit", "donor"):
        folded = label.casefold()
        matches = [i for i, name in enumerate(labels) if name.casefold() == folded]
        if not matches:
            normalized = " ".join(folded.split())
            matches = [i for i, name in enumerate(labels) if " ".join(name.casefold().split()) == normalized]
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


def _log_index(values: np.ndarray, baseline: np.ndarray) -> np.ndarray:
    with np.errstate(over="ignore", under="ignore"):
        ratios = values / baseline
    # Keep ordinary ratios accurate near one. Subnormal ratios lose precision,
    # and ratios outside the float range can still have finite logarithms.
    wide = ~np.isfinite(ratios) | (ratios < np.finfo(float).tiny)
    np.log(ratios, out=ratios, where=~wide)
    if wide.any():
        baseline_logs = np.broadcast_to(np.log(baseline), values.shape)
        ratios[wide] = np.log(values[wide]) - baseline_logs[wide]
    return 100 * ratios


def _post_mean(values: np.ndarray) -> float:
    try:
        return math.fsum(values) / len(values)
    except OverflowError:
        # The sum can exceed the float range even when the mean is finite.
        return mean(map(float, values))


def _write_series(
    path: Path, periods: list[str], observed: np.ndarray, donor_values: np.ndarray,
    weights: np.ndarray, fit_count: int, post: set[int], row_lines: list[int],
) -> None:
    shares = weights / math.fsum(weights)
    with np.errstate(over="ignore", invalid="ignore"):
        synthetic = np.einsum("ij,j->i", donor_values, shares)
        # Center before weighting to retain small gaps on large outcome levels.
        gaps = np.einsum("ij,j->i", observed[:, None] - donor_values, shares)
    unrepresentable = np.flatnonzero(~np.isfinite(synthetic) | ~np.isfinite(gaps))
    if unrepresentable.size:
        exact_weights = [Fraction(float(weight)) for weight in weights]
        weight_sum = sum(exact_weights)
        for i in unrepresentable:
            # Individual differences may overflow even when their weighted sum fits.
            level = sum(Fraction(float(value)) * weight
                        for value, weight in zip(donor_values[i], exact_weights, strict=True)) / weight_sum
            try:
                synthetic[i] = float(level)
                gaps[i] = float(Fraction(float(observed[i])) - level)
            except OverflowError as error:
                raise ValueError(f"line {row_lines[i]} (period {periods[i]!r}): the fitted gap exceeds "
                                 "floating-point range. Rescale the outcome values to reduce their magnitude.") from error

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


def _number(value: float, *, signed: bool = False) -> str:
    sign = "+" if signed else ""
    precision = ".3g" if 0 < abs(value) < 0.0005 else ".3f"
    return format(value, sign + precision)


def _spillover_cap(value: float) -> str:
    precision = ".3g" if value < 0.001 else ".3f"
    with localcontext() as context:
        # Start from the decimal that round-trips to the solver's cap. Keep
        # that cap sufficient when shortening it for display.
        context.rounding = ROUND_CEILING
        return format(Decimal(str(value)), precision)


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
    parser.add_argument("--post", required=True, nargs="+", action="extend",
                        help="distinct periods after --fit-end, averaged for the outcome")
    parser.add_argument("--log-index", metavar="PERIOD",
                        help="use 100 x log(value / value in PERIOD), where PERIOD is on or before --fit-end")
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
        row_lines: list[int] = []
        periods, units, values = read_panel(args.panel, row_lines=row_lines)
        fit_count = _index(periods, args.fit_end, "period") + 1
        post = [_index(periods, label, "period") for label in args.post]
        post_rows = set(post)
        if min(post) < fit_count:
            raise ValueError("post periods must come after --fit-end")
        if len(post_rows) != len(post):
            raise ValueError("list each --post period once")
        if args.log_index is not None:
            baseline = _index(periods, args.log_index, "period")
            if baseline >= fit_count:
                raise ValueError("--log-index period must be on or before --fit-end")
            invalid = values <= 0
            if invalid.any():
                row, column = np.unravel_index(invalid.argmax(), values.shape)
                raise ValueError(f"line {row_lines[row]}, column {column + 2} ({units[column]!r}): "
                                 "use a positive value or omit --log-index.")
            values = _log_index(values, values[baseline])
        treated = _index(units, args.treated, "unit")
        if not math.isfinite(args.slack) or args.slack < 0:
            raise ValueError("--slack must be zero or positive")
        columns = [i for i in range(len(units)) if i != treated]
        donors = [units[i] for i in columns]
        everyone = args.decline is None and args.rise is None
        down = _exposure(args.decline, donors, everyone)
        up = _exposure(args.rise, donors, everyone)

        outcome = np.array([_post_mean(column) for column in values[post].T])
        model = SyntheticControl(values[:fit_count, treated], values[:fit_count][:, columns],
                                 outcome[treated], outcome[columns])
        try:
            best_error, weights = model.fit()
            gap = model.gap(weights)
            low, high = model.gap_range(best_error + args.slack)
            result = model.breakdown(best_error + args.slack, lower_exposure=down, upper_exposure=up)
        except OverflowError as error:
            raise ValueError("The calculated fit, gap, or spillover exceeds floating-point range. "
                             "Rescale the outcome values and --slack to reduce their magnitude.") from error
        except RuntimeError as error:
            message = str(error).rstrip(".")
            raise ValueError(f"{message}. Rescale outcome values and --slack together and try again.") from error
        if args.export_series is not None:
            _write_series(args.export_series, periods, values[:, treated], values[:, columns],
                          weights, fit_count, post_rows, row_lines)
    except (ValueError, OSError) as error:
        parser.error(str(error))

    def named(vector: np.ndarray, include_small: np.ndarray | None = None) -> str:
        magnitudes = np.abs(vector)
        visible = magnitudes >= 0.0005
        if include_small is not None:
            visible |= include_small & (magnitudes > 0)
        parts = [f"{donors[i]} {_number(vector[i])}" for i in np.argsort(-magnitudes) if visible[i]]
        return ", ".join(parts) or "none"

    if result.status == "zero":
        fit = "within the allowed fit error" if args.slack > 0 else "at the best pre-period fit"
        print(f"A gap of zero is possible {fit}, without spillover.")
    elif result.status == "finite":
        units_label = "log points" if args.log_index is not None else "outcome units"
        print(f"Allowing spillover of up to {_spillover_cap(result.radius)} {units_label} per donor "
              "makes a zero gap possible.")
    else:
        print("No spillover in the allowed directions brings the gap to zero.")
    print("This uses the allowed spillover directions and assumes the corrected comparison "
          "predicts the untreated outcome without error.")
    if args.export_series is None:
        print("To check the fit, rerun with --export-series series.csv and open series.csv.")
    else:
        print(f"Wrote fitted series to {args.export_series}")
    print()
    donor_label = "donor" if len(donors) == 1 else "donors"
    print(f"Treated unit: {units[treated]}, {len(donors)} {donor_label}")
    print(f"Fit periods: {periods[0]} to {periods[fit_count - 1]} ({fit_count})")
    print(f"Post-period outcome: mean of {', '.join(args.post)}")
    if args.log_index is not None:
        print(f"Values are 100 x log(value / value in {args.log_index})")
    print()
    print(f"Best fit, largest pre-period error: {_number(best_error)}")
    print(f"Gap at the best fit (treated minus synthetic): {_number(gap, signed=True)}")
    print(f"Weights: {named(weights)}")
    if args.slack > 0:
        print(f"With {args.slack:g} more pre-period error allowed, the gap ranges "
              f"from {_number(low, signed=True)} to {_number(high, signed=True)}")
    if result.status == "finite":
        used = (result.weights > 0) & (result.spillover != 0)
        print(f"Weights at the threshold: {named(result.weights, used)}")
        print(f"Donor shifts at the threshold (approximate): {named(np.where(used, result.spillover, 0.0), used)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
