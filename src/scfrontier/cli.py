"""Command line: fit a synthetic control from a panel CSV and report the spillover threshold."""

from __future__ import annotations

import argparse
import csv
import math
import re
from contextlib import suppress
from datetime import date
from decimal import ROUND_CEILING, Decimal, localcontext
from fractions import Fraction
from html import escape
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from statistics import mean
from typing import Callable, Iterator, Sequence, TextIO

import numpy as np

from ._exact import InfeasibleFitError, RationalVector, fitted_outcome, float_ceiling, rational
from .frontier import ROUNDING, SyntheticControl


_GROUPED_NUMBER = re.compile(r"[+-]?[1-9][0-9]{0,2}(?:,[0-9]{3})+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
_ISO_PERIOD = re.compile(r"[0-9]{4}-[0-9]{2}(?:-[0-9]{2})?")
_SLASH_YEAR_FIRST = re.compile(r"([0-9]{4})/([0-9]{1,2})/([0-9]{1,2})")
_SLASH_MONTH_FIRST = re.compile(r"([0-9]{1,2})/([0-9]{1,2})/([0-9]{4})")


class _StoreOnce(argparse.Action):
    def __call__(
        self, parser: argparse.ArgumentParser, namespace: argparse.Namespace,
        values: object, option_string: str | None = None,
    ) -> None:
        if getattr(namespace, self.dest) is not None:
            raise argparse.ArgumentError(self, "specify this option only once")
        setattr(namespace, self.dest, values)


def _uses_iso_periods(periods: list[str]) -> bool:
    width = len(periods[0])
    if not all(len(period) == width and _ISO_PERIOD.fullmatch(period) for period in periods):
        return False
    try:
        for period in periods:
            date.fromisoformat(f"{period}-01" if width == 7 else period)
    except ValueError:
        return False
    return True


def _scenario_date_parts(label: str) -> tuple[str, str, str] | None:
    if _ISO_PERIOD.fullmatch(label):
        year, month, day = (label + ("-01" if len(label) == 7 else "")).split("-")
        return year, month, day
    if match := _SLASH_YEAR_FIRST.fullmatch(label):
        return match[1], match[2], match[3]
    if match := _SLASH_MONTH_FIRST.fullmatch(label):
        return match[3], match[1], match[2]
    return None


def _check_scenario_dates(periods: list[str], lines: list[int], header: str) -> None:
    parsed = [_scenario_date_parts(label) for label in periods]
    if None in parsed:
        return
    previous: tuple[date, str] | None = None
    for label, parts, line in zip(periods, parsed, lines, strict=True):
        assert parts is not None
        location = f"line {line}, column 1 ({header!r})"
        try:
            current = date(*map(int, parts))
        except ValueError as error:
            raise ValueError(f"{location}: invalid date {label!r}. Use a valid calendar date.") from error
        if previous is not None:
            if current < previous[0]:
                raise ValueError(f"{location}: {label!r} comes before {previous[1]!r}. "
                                 "Sort the rows by period from earliest to latest.")
            if current == previous[0]:
                raise ValueError(f"{location}: {label!r} is the same date as {previous[1]!r}. "
                                 "Keep one row per period.")
        previous = current, label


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
                             "Remove commas or use groups of three digits with no leading zeros. "
                             "Use a decimal point for fractions.")
        cell = cell.replace(",", "")
    try:
        value = float(cell)
    except ValueError as error:
        raise ValueError(f"{location}: expected a number, got {cell!r}. "
                         "Use one row per period and one numeric column per unit. "
                         "Remove metadata columns or reshape a long table first.") from error
    if not math.isfinite(value):
        raise ValueError(f"{location}: expected a finite number, got {cell!r}")
    if value == 0 and Decimal(cell.lower().partition("e")[0]):
        raise ValueError(f"{location}: {cell!r} is too small to represent as a nonzero value. "
                         "Rescale the outcome values so their magnitudes are larger.")
    return value


def read_panel(path: Path, *, row_lines: list[int] | None = None) -> tuple[list[str], list[str], np.ndarray]:
    """Return panel data and optionally collect the starting line of each data row."""
    periods, units, _, values = _read_panel(path, row_lines)
    return periods, units, values


def _read_panel(
    path: Path, row_lines: list[int] | None,
    select_units: Callable[[list[str]], list[int]] | None = None,
    *, scenario_dates: bool = False,
) -> tuple[list[str], list[str], list[int], np.ndarray]:
    """Return the full unit header, plus the source indices of the loaded values."""
    periods: list[str] = []
    seen_periods: set[str] = set()
    values: list[list[float]] = []
    reversal: tuple[int, str, str] | None = None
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

        columns = list(range(len(units))) if select_units is None else select_units(units)
        for line, row in rows:
            if len(row) <= columns[-1] + 1:
                missing = next(i + 1 for i in columns if i + 1 >= len(row))
                raise ValueError(f"line {line}, column {missing + 1} ({header[missing]!r}): missing field. "
                                 "Add the missing observation.")
            if len(row) > len(header):
                raise ValueError(f"line {line}, column {len(header) + 1}: unexpected field. "
                                 "Remove extra fields or quote numbers that contain commas.")
            period = row[0]
            if not period:
                raise ValueError(f"line {line}, column 1: missing period label")
            if period in seen_periods:
                raise ValueError(f"line {line}, column 1: duplicate period label {period!r}")
            if reversal is None and periods and period < periods[-1]:
                reversal = line, periods[-1], period
            periods.append(period)
            seen_periods.add(period)
            values.append([_panel_value(row[i + 1], line, i + 2, units[i]) for i in columns])
            if row_lines is not None:
                row_lines.append(line)

    if not periods:
        raise ValueError(f"line {header_line + 1}, column 1: expected at least one data row")
    if scenario_dates and row_lines is not None:
        _check_scenario_dates(periods, row_lines, header[0])
    elif reversal is not None and _uses_iso_periods(periods):
        line, previous, current = reversal
        raise ValueError(f"line {line}, column 1 ({header[0]!r}): {current!r} comes before {previous!r}. "
                         "Sort the rows by period from earliest to latest.")
    return periods, units, columns, np.array(values)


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


def _listed_donors(units: list[str], treated: int, names: str, option: str) -> set[int]:
    try:
        labels = next(csv.reader([names.strip()], strict=True, skipinitialspace=True))
    except csv.Error as error:
        raise ValueError(f"{option}: use comma-separated column names and quote any name containing a comma.") from error
    if not labels or any(not label.strip() for label in labels):
        raise ValueError(f"{option}: list nonempty column names separated by commas.")
    columns = set()
    for label in labels:
        try:
            column = _index(units, label.strip(), "donor")
        except ValueError as error:
            raise ValueError(f"{option}: {error}. Check the column names in the panel header.") from error
        if column == treated:
            raise ValueError(f"{option}: {units[treated]!r} is the treated unit. Remove it from the donor list.")
        columns.add(column)
    return columns


def _exposure(names: Sequence[str] | None, donors: list[str], everyone: bool) -> np.ndarray:
    if names is None:
        return np.ones(len(donors)) if everyone else np.zeros(len(donors))
    exposure = np.zeros(len(donors))
    for name in names:
        exposure[_index(donors, name, "donor")] = 1.0
    return exposure


def _donor_names(donors: list[str]) -> str:
    return ", ".join(repr(name) if any(char in name for char in ",\r\n") else name for name in donors)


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


def _write_series(
    path: Path, periods: list[str], observed: np.ndarray, donor_values: np.ndarray,
    weights: np.ndarray, fit_count: int, post: set[int], row_lines: list[int],
    exact_weights: RationalVector | None,
) -> None:
    shares = weights / math.fsum(weights)
    with np.errstate(over="ignore", invalid="ignore"):
        synthetic = np.einsum("ij,j->i", donor_values, shares)
        # Center before weighting to retain small gaps on large outcome levels.
        differences = observed[:, None] - donor_values
        gaps = np.einsum("ij,j->i", differences, shares)
        level_scale = np.einsum("ij,j->i", np.abs(donor_values), shares)
        gap_scale = np.einsum("ij,j->i", np.abs(differences), shares)
    uncertain = (~np.isfinite(synthetic) | ~np.isfinite(gaps)
                 | ((level_scale > 0) & (np.abs(synthetic) <= ROUNDING * level_scale))
                 | ((gap_scale > 0) & (np.abs(gaps) <= ROUNDING * gap_scale)))
    if uncertain.any():
        exact_weights = rational(weights) if exact_weights is None else exact_weights
        for i in np.flatnonzero(uncertain):
            level, gap = fitted_outcome(Fraction(float(observed[i])), rational(donor_values[i]), exact_weights)
            try:
                synthetic[i], gaps[i] = float(level), float(gap)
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


def _scenario_number(value: float) -> str:
    magnitude = abs(value)
    precision = ".3g" if 0 < magnitude < 0.05 or magnitude >= 1e9 else ".1f"
    return format(value, precision)


def _write_scenarios(
    path: Path, settings: dict[str, str | float | None],
    scenarios: list[tuple[float, float, float, bool]],
    *, panel_name: str, best_error: float, series_path: Path | None,
) -> None:
    headers = ("Spillover cap per donor", "Lowest gap", "Highest gap", "Includes zero")
    markdown = path.suffix.lower() == ".md"
    try:
        handle = path.open("x", newline="", encoding="utf-8" if markdown else "utf-8-sig")
    except FileExistsError as error:
        raise ValueError(f"{path}: file already exists. Choose a new output path.") from error
    try:
        with handle:
            if markdown:
                notes = {"Input file": panel_name, **settings}
                if series_path is not None:
                    notes["Fitted series file"] = series_path.name
                    with suppress(PackageNotFoundError):
                        notes["scfrontier version"] = version("scfrontier")
                del notes["Scale"]
                cap = notes.pop("Fit error cap")
                fit_error = _scenario_number(best_error)
                notes["Largest absolute pre-period error"] = f"{fit_error} at the best fit, {cap} allowed"
                for name, value in notes.items():
                    if value is not None:
                        label = escape(" ".join(str(value).splitlines()) or "None", quote=False)
                        label = re.sub(r"([\\|`*_\[\]~])", r"\\\1", label)
                        handle.write(f"- **{name}** {label}\n")
                handle.write("\nThe gap averages the observed minus the spillover-adjusted synthetic outcome "
                             "over the post periods. The calculation assumes the corrected comparison "
                             "predicts the untreated outcome without error. Bounds are rounded for display.\n")
                handle.write("\n| " + " | ".join(headers) + " |\n")
                handle.write("| ---: | ---: | ---: | --- |\n")
                for radius, low, high, includes_zero in scenarios:
                    answer = "Yes" if includes_zero else "No"
                    handle.write(f"| {radius} | {_scenario_number(low)} | {_scenario_number(high)} | {answer} |\n")
            else:
                fields = {name: value for name, value in settings.items() if value is not None and value != ""}
                writer = csv.writer(handle)
                writer.writerow((*fields, *headers))
                for radius, low, high, includes_zero in scenarios:
                    writer.writerow((*fields.values(), radius, low, high, "Yes" if includes_zero else "No"))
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
    parser.add_argument("--treated", action=_StoreOnce, required=True, help="name of the treated unit's column")
    parser.add_argument("--fit-end", action=_StoreOnce, required=True, help="last period used to fit the weights")
    parser.add_argument("--post", required=True, nargs="+", action="extend",
                        help="distinct periods after --fit-end, averaged for the outcome")
    scale = parser.add_mutually_exclusive_group()
    scale.add_argument("--log-index", action=_StoreOnce, metavar="PERIOD",
                       help="use 100 x log(value / value in PERIOD), where PERIOD is on or before --fit-end")
    scale.add_argument("--units", action=_StoreOnce, metavar="LABEL",
                       help="label untransformed values in the report, for example 'packs per person'")
    fit_limit = parser.add_mutually_exclusive_group()
    fit_limit.add_argument("--slack", action=_StoreOnce, type=float,
                           help="extra pre-period error allowed beyond the best fit (default 0)")
    fit_limit.add_argument("--fit-cap", action=_StoreOnce, type=float, metavar="ERROR",
                           help="absolute limit on the largest pre-period error")
    parser.add_argument("--donors", action="append", metavar="NAMES",
                        help="use only these comma-separated donor columns")
    parser.add_argument("--exclude", action="append", metavar="NAMES",
                        help="remove these comma-separated columns from the donor pool")
    parser.add_argument("--decline", nargs="+", action="extend", metavar="DONOR",
                        help="donors the treatment may have pushed down")
    parser.add_argument("--rise", nargs="+", action="extend", metavar="DONOR",
                        help="donors the treatment may have pushed up")
    parser.add_argument("--spillover-caps", action=_StoreOnce, type=float, nargs="+", metavar="CAP",
                        help="per-donor limits to compare in a scenario table")
    parser.add_argument("--export-series", action=_StoreOnce, type=Path, metavar="PATH",
                        help="write treated and synthetic series for one best fit to a new CSV file")
    parser.add_argument("--export-scenarios", action=_StoreOnce, type=Path, metavar="PATH",
                        help="write a new CSV or Markdown table for --spillover-caps")
    parser.add_argument("--details", action="store_true", help="list all donors, including those with zero weight")
    args = parser.parse_args(argv)
    scenario_path = args.export_scenarios
    series_path = args.export_series
    if (args.spillover_caps is None) != (scenario_path is None):
        parser.error("use --spillover-caps and --export-scenarios together")
    if scenario_path is not None:
        if series_path == scenario_path:
            parser.error("choose different paths for --export-series and --export-scenarios")
        if scenario_path.suffix.lower() not in (".csv", ".md"):
            parser.error("--export-scenarios: use a .csv or .md path")
        if any(not math.isfinite(cap) or cap < 0 for cap in args.spillover_caps):
            parser.error("--spillover-caps must be zero or positive and finite")
        if args.log_index is None and not (args.units and args.units.strip()):
            parser.error("set --units for a scenario table on the original scale")
    if args.slack is None:
        args.slack = 0.0

    filtering = args.donors is not None or args.exclude is not None
    new_report = filtering or args.fit_cap is not None or args.details
    units_label = "log points" if args.log_index is not None else args.units or "outcome units"

    def select_units(units: list[str]) -> list[int]:
        treated = _index(units, args.treated, "unit")
        if args.donors is None:
            donors = set(range(len(units))) - {treated}
        else:
            donors = set()
            for names in args.donors:
                donors.update(_listed_donors(units, treated, names, "--donors"))
        for names in args.exclude or []:
            donors -= _listed_donors(units, treated, names, "--exclude")
        if not donors:
            raise ValueError("No donors remain. Keep at least one donor with --donors or remove it from --exclude.")
        return sorted(donors | {treated})

    try:
        row_lines: list[int] = []
        if args.fit_cap is not None and (not math.isfinite(args.fit_cap) or args.fit_cap < 0):
            raise ValueError("--fit-cap must be zero or positive and finite")
        try:
            periods, units, panel_columns, values = _read_panel(
                args.panel, row_lines, select_units if filtering else None,
                scenario_dates=scenario_path is not None,
            )
        except ValueError as error:
            raise ValueError(f"{args.panel}: {error}") from error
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
                source_column = panel_columns[column]
                location = f"{args.panel}: " if new_report or scenario_path is not None else ""
                raise ValueError(f"{location}line {row_lines[row]}, column {source_column + 2} ({units[source_column]!r}): "
                                 "use a positive value or omit --log-index.")
            values = _log_index(values, values[baseline])
        source_treated = _index(units, args.treated, "unit")
        treated = panel_columns.index(source_treated)
        if not math.isfinite(args.slack) or args.slack < 0:
            raise ValueError("--slack must be zero or positive")
        columns = [i for i in range(len(panel_columns)) if i != treated]
        donors = [units[panel_columns[i]] for i in columns]
        all_donors = [name for i, name in enumerate(units) if i != source_treated]
        selected_donors = [all_donors.index(name) for name in donors]
        everyone = args.decline is None and args.rise is None
        down = _exposure(args.decline, all_donors, everyone)[selected_donors]
        up = _exposure(args.rise, all_donors, everyone)[selected_donors]

        try:
            # Form the gap from exact means so rounding two large levels cannot erase it.
            outcome = [mean(rational(column)) for column in values[post].T]
            donor_outcome = tuple(outcome[column] for column in columns)
            model = SyntheticControl(values[:fit_count, treated], values[:fit_count][:, columns],
                                     outcome[treated], donor_outcome)
            best_error, weights = model.fit()
            cap = best_error + args.slack if args.fit_cap is None else args.fit_cap
            solver_cap = cap
            if args.fit_cap is None and args.slack == 0 and best_error:
                exact_cap, _ = model._exact_minimax
                if exact_cap != cap:
                    solver_cap = exact_cap
            try:
                low, high = model.gap_range(solver_cap)
            except InfeasibleFitError:
                if args.fit_cap is None or cap >= best_error:
                    raise
                increase = float_ceiling(Fraction(best_error) - Fraction(cap))
                print("No nonnegative donor weights summing to one keep the largest absolute pre-period error "
                      f"within the fit cap of {cap}.")
                print(f"Donors: {_donor_names(donors)}")
                print(f"Increase --fit-cap by {increase} to {best_error} ({units_label}) to make the fit feasible.")
                if series_path is not None:
                    print("No fitted series was written.")
                if scenario_path is not None:
                    print("No scenario table was written.")
                return 0
            exact_weights = None
            if model._exact is not None and (scenario_path is None or series_path is not None):
                exact_weights = model._exact_minimax[1]
            if scenario_path is not None:
                scenarios = []
                for radius in args.spillover_caps:
                    lower, upper = low, high
                    if radius:
                        lower, upper = model.gap_range(solver_cap, radius, lower_exposure=down, upper_exposure=up)
                    scenarios.append((radius, lower, upper, lower <= 0 <= upper))
                settings = {
                    "Treated unit": units[source_treated],
                    "Fit start": periods[0],
                    "Fit end": periods[fit_count - 1],
                    "Post periods": _donor_names([periods[i] for i in post]),
                    "Units": units_label.strip(),
                    "Fit error cap": cap,
                    "Fit slack": args.slack if args.fit_cap is None else None,
                    "Scale": "log index" if args.log_index is not None else "original",
                    "Index base period": args.log_index,
                    "Donors": _donor_names(donors),
                    "Donors allowed to rise": _donor_names([name for name, allowed in zip(donors, up) if allowed]),
                    "Donors allowed to decline": _donor_names([name for name, allowed in zip(donors, down) if allowed]),
                }
            else:
                gap = (float(fitted_outcome(outcome[treated], donor_outcome, exact_weights)[1])
                       if exact_weights is not None else model.gap(weights))
                result = model.breakdown(solver_cap, lower_exposure=down, upper_exposure=up)
        except OverflowError as error:
            raise ValueError("The calculated fit, gap, or spillover exceeds floating-point range. "
                             "Rescale the outcome values and --slack to reduce their magnitude.") from error
        except RuntimeError as error:
            message = str(error).rstrip(".")
            raise ValueError(f"{message}. Rescale outcome values and --slack together and try again.") from error
        if scenario_path is not None:
            _write_scenarios(scenario_path, settings, scenarios, panel_name=args.panel.name,
                             best_error=best_error, series_path=series_path)
        if series_path is not None:
            try:
                _write_series(series_path, periods, values[:, treated], values[:, columns],
                              weights, fit_count, post_rows, row_lines, exact_weights)
            except (ValueError, OSError):
                if scenario_path is not None:
                    with suppress(OSError):
                        scenario_path.unlink()
                raise
        if scenario_path is not None:
            count = sum(includes_zero for _, _, _, includes_zero in scenarios)
            print(f"Zero is possible at {count} of {len(scenarios)} spillover caps.")
            print(f"Wrote scenarios to {scenario_path}")
            if series_path is not None:
                print(f"Wrote series for one best fit to {series_path}")
            return 0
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
        fit = "within the allowed fit error" if args.slack > 0 or args.fit_cap is not None else "at the best pre-period fit"
        print(f"A gap of zero is possible {fit}, without spillover.")
    elif result.status == "finite":
        print(f"Allowing spillover of up to {_spillover_cap(result.radius)} {units_label} per donor "
              "makes a zero gap possible.")
    else:
        print("No spillover in the allowed directions brings the gap to zero.")
    if new_report:
        print(f"Donors: {_donor_names(donors)}")
    print(f"Pre-period fit cap: {cap}")
    if everyone:
        print("All donors may decline or rise.")
    else:
        for direction, exposure in (("decline", down), ("rise", up)):
            allowed = _donor_names([name for name, movable in zip(donors, exposure) if movable])
            print(f"Donors allowed to {direction}: {allowed or 'none'}")
    print("This uses the allowed spillover directions and assumes the corrected comparison "
          "predicts the untreated outcome without error.")
    if series_path is not None:
        print(f"Wrote series for one best fit to {series_path}")
    else:
        print("To check the fit, rerun with --export-series series.csv and open series.csv.")
    print()
    donor_label = "donor" if len(donors) == 1 else "donors"
    print(f"Treated unit: {units[source_treated]}, {len(donors)} {donor_label}")
    print(f"Fit periods: {periods[0]} to {periods[fit_count - 1]} ({fit_count})")
    print(f"Post-period outcome: mean of {', '.join(args.post)}")
    if args.log_index is not None:
        print(f"Values are 100 x log(value / value in {args.log_index})")
    else:
        print(f"Values are in {units_label}.")
    print(f"Without spillover, the gap ranges from {_number(low, signed=True)} to {_number(high, signed=True)}")
    print()
    print(f"Best fit, largest pre-period error: {_number(best_error)}")
    print(f"Gap at one best fit (treated minus synthetic): {_number(gap, signed=True)}")
    print(f"Weights: {named(weights)}")
    if result.status == "finite":
        used = (result.weights > 0) & (result.spillover != 0)
        print(f"Weights at the threshold: {named(result.weights, used)}")
        print(f"Donor shifts at the threshold (approximate): {named(np.where(used, result.spillover, 0.0), used)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
