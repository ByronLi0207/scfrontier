"""Command line: fit a synthetic control from a panel CSV and report the spillover threshold."""

from __future__ import annotations

import argparse
import csv
import math
import re
import sys
from contextlib import suppress
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_CEILING, Decimal, localcontext
from fractions import Fraction
from html import escape
from importlib.metadata import PackageNotFoundError, version
from io import TextIOWrapper
from pathlib import Path
from statistics import mean
from typing import Callable, Iterator, Sequence, TextIO

import numpy as np

from ._exact import InfeasibleFitError, RationalVector, fitted_outcome, float_ceiling, rational
from .frontier import ROUNDING, SyntheticControl, _OutcomeRangeError


_GROUPED_NUMBER = re.compile(r"[+-]?[1-9][0-9]{0,2}(?:,[0-9]{3})+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
_DECIMAL_COMMA_NUMBER = re.compile(
    r"[+-]?(?:[0-9]+|[1-9][0-9]{0,2}([ \u00a0\u202f])[0-9]{3}(?:\1[0-9]{3})*)"
    r"(?:,[0-9]+)?(?:[eE][+-]?[0-9]+)?"
)
_ISO_PERIOD = re.compile(r"[0-9]{4}-[0-9]{2}(?:-[0-9]{2})?")
_ISO_WEEK = re.compile(r"[0-9]{4}-W[0-9]{2}")
_SLASH_YEAR_FIRST = re.compile(r"([0-9]{4})/([0-9]{1,2})/([0-9]{1,2})")
_SLASH_YEAR_LAST = re.compile(r"([0-9]{1,2})/([0-9]{1,2})/([0-9]{4})")
_UNUSED_PERIOD_HELP = "If this period is unused, remove its entire row from the analysis CSV."
_THRESHOLD_HEADER = "Minimum spillover cap for zero"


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
    if match := _SLASH_YEAR_LAST.fullmatch(label):
        return match[3], match[1], match[2]
    return None


def _calendar_period_order(
    periods: list[str], lines: list[int], header: str, column: int = 1, *, sort: bool = False,
) -> list[str]:
    parsed = [_scenario_date_parts(label) for label in periods]
    if not sort and None in parsed:
        return periods
    dates: dict[date, str] = {}
    previous: date | None = None
    for label, parts, line in zip(periods, parsed, lines, strict=True):
        if parts is None:
            continue
        location = f"line {line}, column {column} ({header!r})"
        try:
            current = date(*map(int, parts))
        except ValueError as error:
            raise ValueError(f"{location}: invalid date {label!r}. Use a valid calendar date. "
                             "Convert day-first dates to YYYY-MM-DD before saving the CSV.") from error
        if not sort and previous is not None and current < previous:
            raise ValueError(f"{location}: {label!r} comes before {dates[previous]!r}. "
                             "Sort the rows by period from earliest to latest.")
        if current in dates:
            raise ValueError(f"{location}: {label!r} is the same date as {dates[current]!r}. "
                             "Use one label for each date.")
        dates[current] = label
        previous = current
    if sort and len(dates) == len(periods):
        return [dates[day] for day in sorted(dates)]
    return periods


def _panel_rows(
    handle: TextIO, *, preserve_header: bool = False, delimiter: str = ",",
) -> Iterator[tuple[int, list[str]]]:
    reader = csv.reader(handle, strict=True, skipinitialspace=True, delimiter=delimiter)
    line = 1
    try:
        for row in reader:
            cells = [cell.strip() for cell in row]
            if any(cells):
                yield line, row if preserve_header else cells
                preserve_header = False
            line = reader.line_num + 1
    except csv.Error as error:
        raise ValueError(f"line {line}: invalid CSV ({error})") from error


def _panel_value(
    cell: str, line: int, column: int, header: str, *, long_format: bool = False, decimal_comma: bool = False,
) -> float:
    location = f"line {line}, column {column} ({header!r})"
    if not cell:
        help_text = "If this period is unused, remove all rows for that period." if long_format else _UNUSED_PERIOD_HELP
        raise ValueError(f"{location}: empty cell. Fill in the missing observation. {help_text}")
    if decimal_comma:
        if not _DECIMAL_COMMA_NUMBER.fullmatch(cell):
            raise ValueError(f"{location}: invalid decimal-comma number {cell!r}. "
                             "Use a decimal comma, such as 1200,25, and spaces for any thousands groups.")
        cell = "".join(cell.split()).replace(",", ".")
    elif "," in cell:
        if not _GROUPED_NUMBER.fullmatch(cell):
            if long_format:
                raise ValueError(f"{location}: invalid number {cell!r}. "
                                 "Use a decimal point for fractions, such as 1200.25. "
                                 'Remove thousands separators or use quoted groups such as "1,200.25".')
            raise ValueError(f"{location}: invalid thousands grouping in {cell!r}. "
                             "Remove commas or use groups of three digits with no leading zeros. "
                             "Use a decimal point for fractions.")
        cell = cell.replace(",", "")
    try:
        value = float(cell)
    except ValueError as error:
        if long_format:
            raise ValueError(f"{location}: expected a number, got {cell!r}. "
                             "Choose the numeric outcome column as the third name in --long.") from error
        raise ValueError(f"{location}: expected a number, got {cell!r}. "
                         "Use one row per period and one numeric column per unit. "
                         "Remove metadata columns or reshape a long table first. "
                         "In a wide panel, use --exclude to skip metadata columns "
                         "or --donors to list the columns to use as donors. "
                         "Use --long UNIT,PERIOD,VALUE to read a long CSV directly.") from error
    if not math.isfinite(value):
        help_text = (". Replace missing or infinite values with finite observations. "
                     "Rescale any outcome values that exceed floating-point range." if long_format else "")
        raise ValueError(f"{location}: expected a finite number, got {cell!r}{help_text}")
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
    *, scenario_dates: bool = False, sort_periods: bool = False,
) -> tuple[list[str], list[str], list[int], np.ndarray]:
    """Return the full unit header, plus the source indices of the loaded values."""
    periods: list[str] = []
    seen_periods: set[str] = set()
    values: list[list[float]] = []
    line_numbers = row_lines if row_lines is not None else []
    line_offset = len(line_numbers)
    reversal: tuple[int, str, str] | None = None
    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = _panel_rows(handle)
        header_line, header = next(rows, (1, []))
        header_width = len(header)
        while header and not header[-1]:
            header.pop()
        if len(header) < 3:
            raise ValueError(f"line {header_line}, column {len(header) + 1}: "
                             "expected a header with a period column and at least two unit columns")
        units = header[1:]
        seen_units: set[str] = set()
        for column, name in enumerate(units, start=2):
            if not name:
                raise ValueError(f"line {header_line}, column {column}: missing unit name. "
                                 "Name the column or remove it from the CSV.")
            if name in seen_units:
                raise ValueError(f"line {header_line}, column {column}: duplicate unit name {name!r}")
            seen_units.add(name)

        columns = list(range(len(units))) if select_units is None else select_units(units)
        for line, row in rows:
            if len(row) <= columns[-1] + 1:
                missing = next(i + 1 for i in columns if i + 1 >= len(row))
                raise ValueError(f"line {line}, column {missing + 1} ({header[missing]!r}): missing field. "
                                 f"Add the missing observation. {_UNUSED_PERIOD_HELP}")
            if len(row) > header_width:
                raise ValueError(f"line {line}, column {header_width + 1}: unexpected field. "
                                 "Remove extra fields or quote numbers that contain commas.")
            for column, cell in enumerate(row[len(header):], start=len(header) + 1):
                if cell:
                    raise ValueError(f"line {line}, column {column}: data under an unnamed column. "
                                     f"Give column {column} a name on line {header_line} or remove it from the CSV.")
            period = row[0]
            if not period:
                raise ValueError(f"line {line}, column 1: missing period label")
            if sort_periods and (not _ISO_PERIOD.fullmatch(period) or (periods and len(period) != len(periods[0]))):
                raise ValueError(f"line {line}, column 1 ({header[0]!r}): --sort-periods requires all periods "
                                 f"to be YYYY-MM months or all to be YYYY-MM-DD dates, got {period!r}.")
            if period in seen_periods:
                raise ValueError(f"line {line}, column 1: duplicate period label {period!r}")
            if reversal is None and periods and period < periods[-1]:
                reversal = line, periods[-1], period
            periods.append(period)
            seen_periods.add(period)
            values.append([_panel_value(row[i + 1], line, i + 2, units[i]) for i in columns])
            line_numbers.append(line)

    if not periods:
        raise ValueError(f"line {header_line + 1}, column 1: expected at least one data row")
    if sort_periods:
        source_lines = line_numbers[line_offset:]
        ordered = _calendar_period_order(periods, source_lines, header[0], sort=True)
        positions = {label: i for i, label in enumerate(periods)}
        indices = [positions[label] for label in ordered]
        values = [values[i] for i in indices]
        line_numbers[line_offset:] = [source_lines[i] for i in indices]
        periods = ordered
    elif scenario_dates and row_lines is not None:
        _calendar_period_order(periods, row_lines, header[0])
    elif reversal is not None and _uses_iso_periods(periods):
        line, previous, current = reversal
        raise ValueError(f"line {line}, column 1 ({header[0]!r}): {current!r} comes before {previous!r}. "
                         "Sort the rows by period from earliest to latest.")
    return periods, units, columns, np.array(values)


@dataclass(frozen=True)
class _LongSource:
    headers: tuple[str, str, str]
    period_column: int
    value_column: int
    value_lines: list[list[int]]
    filter_description: str | None
    decimal_comma: bool
    day_first: bool

    def report(self) -> None:
        unit, period, value = map(repr, self.headers)
        print(f"Read long CSV using {unit} for units, {period} for periods, and {value} for values.")
        if self.decimal_comma:
            print("Long CSV format: semicolon separator, decimal comma.")
        if self.day_first:
            print("Long CSV periods: day-first dates converted to YYYY-MM-DD.")
        if self.filter_description is not None:
            print(f"Long CSV filter: {self.filter_description}")


def _header_column(name: str, header: list[str], line: int, option: str) -> int:
    def normalized(field: str) -> str:
        return re.sub(r"[\s_-]+", " ", field.strip().casefold())

    matches = [i for i, field in enumerate(header) if field == name]
    if not matches:
        alias = normalized(name)
        matches = [i for i, field in enumerate(header) if field and normalized(field) == alias]
    if not matches:
        raise ValueError(f"line {line}: {option} column {name!r} is missing. Use a name from the CSV header.")
    if len(matches) > 1:
        choices = ", ".join(f"column {i + 1} ({header[i]!r})" for i in matches)
        repair = ("Rename the duplicate headers so the intended column has a unique name."
                  if len({header[i] for i in matches}) == 1 else "Use a unique exact header name.")
        raise ValueError(f"line {line}: {option} column {name!r} is ambiguous: {choices}. {repair}")
    return matches[0]


def _long_columns(spec: str, header: list[str], line: int) -> list[int]:
    usage = "--long: give three CSV column names in unit,period,value order."
    try:
        names = next(csv.reader([spec], strict=True, skipinitialspace=True))
    except csv.Error as error:
        raise ValueError(usage) from error
    if len(names) != 3 or not all(name.strip() for name in names):
        raise ValueError(usage)

    columns = [_header_column(name, header, line, "--long") for name in names]
    if len(set(columns)) != 3:
        raise ValueError("--long: choose three different columns for unit, period, and value.")
    return columns


def _read_long_panel(
    path: Path, spec: str, row_lines: list[int], select_units: Callable[[list[str]], list[int]],
    *, row_filters: Sequence[Sequence[str]] = (), decimal_comma: bool = False, day_first: bool = False,
) -> tuple[list[str], list[str], list[int], np.ndarray, _LongSource]:
    unit_names: dict[str, None] = {}
    period_lines: dict[str, int] = {}
    records: dict[tuple[str, str], tuple[int, str | None]] = {}
    filters: dict[int, str] = {}
    extra_field_hint = ("Remove extra fields or quote fields that contain semicolons." if decimal_comma else
                        "Remove extra fields or quote numbers that contain commas.")
    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = _panel_rows(handle, preserve_header=True, delimiter=";" if decimal_comma else ",")
        header_line, header = next(rows, (1, []))
        unit_col, period_col, value_col = _long_columns(spec, header, header_line)
        unit_field = f"{unit_col + 1} ({header[unit_col]!r})"
        period_field = f"{period_col + 1} ({header[period_col]!r})"
        value_field = f"{value_col + 1} ({header[value_col]!r})"
        label_fields = ((unit_col, unit_field, "unit"), (period_col, period_field, "period"))
        for name, value in row_filters:
            column = _header_column(name, header, header_line, "--long-filter")
            if column in filters:
                raise ValueError(f"line {header_line}, column {column + 1} ({header[column]!r}): "
                                 "specify --long-filter only once for each column.")
            filters[column] = value
        filter_description = " and ".join(f"{header[column]!r} = {value!r}" for column, value in filters.items()) or None
        for line, row in rows:
            if len(row) > len(header):
                raise ValueError(f"line {line}, column {len(header) + 1}: unexpected field. {extra_field_hint}")
            for column in filters:
                if column >= len(row):
                    field = f"{column + 1} ({header[column]!r})"
                    raise ValueError(f"line {line}, column {field}: missing filter field. "
                                     "Add the field used by --long-filter.")
            if any(row[column] != value for column, value in filters.items()):
                continue
            for column, field, kind in label_fields:
                if column >= len(row) or not row[column]:
                    raise ValueError(f"line {line}, column {field}: missing label. Enter a {kind} label.")
            unit, period = row[unit_col], row[period_col]
            if day_first:
                match = _SLASH_YEAR_LAST.fullmatch(period)
                location = f"line {line}, column {period_field}"
                if match is None:
                    raise ValueError(f"{location}: --long-day-first expects a date in DD/MM/YYYY format, got {period!r}.")
                day, month, year = map(int, match.groups())
                try:
                    period = date(year, month, day).isoformat()
                except ValueError as error:
                    raise ValueError(f"{location}: invalid day-first date {period!r}. Use a valid calendar date.") from error
            unit_names[unit] = None
            period_lines.setdefault(period, line)
            if (period, unit) in records:
                first_line, _ = records[period, unit]
                raise ValueError(f"line {line}, columns {unit_field} and {period_field}: duplicate observation "
                                 f"for unit {unit!r}, period {period!r} (first seen on line {first_line}). "
                                 "Keep one observation per unit and period.")
            cell = row[value_col] if value_col < len(row) else None
            records[period, unit] = line, cell

    if not records:
        if filter_description is not None:
            raise ValueError(f"--long-filter: no data rows match {filter_description}. Check the exact cell value.")
        raise ValueError(f"line {header_line + 1}: expected at least one data row")
    units = list(unit_names)
    if len(units) == 1:
        first_line = next(iter(period_lines.values()))
        raise ValueError(f"line {first_line}, column {unit_field}: the panel contains only unit {units[0]!r}. "
                         "Add a donor unit with an observation for each period.")
    columns = select_units(units)
    if all(_ISO_WEEK.fullmatch(label) for label in period_lines):
        for label, line in period_lines.items():
            try:
                date.fromisocalendar(int(label[:4]), int(label[-2:]), 1)
            except ValueError as error:
                raise ValueError(f"line {line}, column {period_field}: invalid ISO week {label!r}. "
                                 "Use a valid ISO week in YYYY-Www format.") from error
        # Valid fixed-width ISO week labels sort chronologically as text.
        periods = sorted(period_lines)
    else:
        periods = _calendar_period_order(
            list(period_lines), list(period_lines.values()), header[period_col], period_col + 1, sort=True,
        )
    row_lines.extend(period_lines[period] for period in periods)

    values, value_lines = [], []
    value_header = header[value_col]
    selected = [units[i] for i in columns]
    for period in periods:
        period_values, period_value_lines = [], []
        for unit in selected:
            if (period, unit) not in records:
                raise ValueError(f"line {period_lines[period]}, column {period_field}: missing observation. "
                                 f"Add a row for {unit!r} with period {period!r} and a value in column {value_field}.")
            line, cell = records[period, unit]
            if cell is None:
                raise ValueError(f"line {line}, column {value_field}: missing field. Add the missing outcome value.")
            period_values.append(_panel_value(cell, line, value_col + 1, value_header,
                                              long_format=True, decimal_comma=decimal_comma))
            period_value_lines.append(line)
        values.append(period_values)
        value_lines.append(period_value_lines)
    source = _LongSource(
        (header[unit_col], header[period_col], value_header),
        period_col + 1, value_col + 1, value_lines, filter_description, decimal_comma, day_first,
    )
    return periods, units, columns, np.array(values), source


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
        choices = ", ".join(map(repr, labels))
        raise ValueError(f"{kind} {label!r} is not in the panel header. Use an exact column name: {choices}.")
    raise ValueError(f"{kind} {label!r} is not in the panel")


def _date_key(label: str) -> tuple[date, bool] | None:
    parts = _scenario_date_parts(label)
    if parts is not None:
        try:
            return date(*map(int, parts)), bool(_ISO_PERIOD.fullmatch(label) and len(label) == 7)
        except ValueError:
            pass
    return None


def _window_period(periods: list[str], label: str, location: str, *, iso_only: bool = False) -> int:
    if label in periods:
        return periods.index(label)
    if iso_only:
        raise ValueError(f"{location}: period {label!r} is missing from the panel. "
                         "With --long-day-first, use a YYYY-MM-DD period from the panel.")
    key = _date_key(label)
    if key is not None:
        for i, period in enumerate(periods):
            if _date_key(period) == key:
                return i
    if not label:
        raise ValueError(f"{location}: missing period. Enter a period from the panel.")
    if key is None and _scenario_date_parts(label) is not None:
        raise ValueError(f"{location}: invalid date {label!r}. Use a valid calendar date.")
    raise ValueError(f"{location}: period {label!r} is missing from the panel. Use a period from the panel.")


@dataclass(frozen=True)
class _Window:
    label: str
    first: int
    last: int

    def rows(self) -> range:
        return range(self.first, self.last + 1)


def _read_windows(path: Path, periods: list[str], fit_count: int, *, iso_only: bool = False) -> list[_Window]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = _panel_rows(handle, preserve_header=True)
        header_line, header = next(rows, (1, []))
        quarter, start, end = (_header_column(name, header, header_line, "--windows")
                               for name in ("quarter", "post_start", "post_end"))
        seen = set()
        windows = []
        last_line = header_line
        for line, row in rows:
            last_line = line
            if len(row) > len(header):
                raise ValueError(f"line {line}, column {len(header) + 1}: unexpected field. "
                                 "Remove extra fields or quote labels that contain commas.")
            locations = [f"line {line}, column {i + 1} ({header[i]!r})" for i in (quarter, start, end)]
            for i, location in zip((quarter, start, end), locations, strict=True):
                if i >= len(row) or not row[i]:
                    raise ValueError(f"{location}: missing value. Fill in the quarter and both panel periods.")
            label = row[quarter]
            if label in seen:
                raise ValueError(f"{locations[0]}: duplicate quarter {label!r}. Use a unique label for each window.")
            first = _window_period(periods, row[start], locations[1], iso_only=iso_only)
            last = _window_period(periods, row[end], locations[2], iso_only=iso_only)
            if first < fit_count:
                raise ValueError(f"{locations[1]}: start must come after --fit-end. Use a later panel period.")
            if last < first:
                raise ValueError(f"{locations[2]}: end comes before start. Use the start period or a later period.")
            seen.add(label)
            windows.append(_Window(label, first, last))
        if not windows:
            raise ValueError(f"line {last_line + 1}, column {quarter + 1} ({header[quarter]!r}): "
                             "add at least one post window.")
    return windows


def _warn_one_row_holdout(location: str, description: str) -> None:
    print(f"Warning: {location}: {description} has only one training row. "
          "One row cannot show how well the donor weights track changes over time. "
          "Choose a later holdout start with at least two earlier panel rows.", file=sys.stderr)


def _read_holdout_windows(
    path: Path, periods: list[str], fit_count: int, baseline: int | None, *, iso_only: bool = False,
) -> list[_Window]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = _panel_rows(handle)
        header_line, header = next(rows, (1, []))
        names = [re.sub(r"[\s_]+", "_", cell.casefold()) for cell in header]
        required = ("window", "holdout_start", "holdout_end")
        for name in required:
            if names.count(name) != 1:
                raise ValueError(f"line {header_line}, column {name!r}: include exactly one {name} header.")
        label_column, start, end = indices = [names.index(name) for name in required]
        seen: set[str] = set()
        windows: list[_Window] = []
        for line, row in rows:
            if len(row) > len(header):
                raise ValueError(f"line {line}, column {len(header) + 1}: unexpected field. "
                                 "Remove extra fields or quote labels that contain commas.")
            locations = [f"line {line}, column {i + 1} ({header[i]!r})" for i in indices]
            for i, location in zip(indices, locations, strict=True):
                if i >= len(row) or not row[i]:
                    raise ValueError(f"{location}: missing value. Fill in the window label and both panel periods.")
            label_location, start_location, end_location = locations
            label = row[label_column]
            if label in seen:
                raise ValueError(f"{label_location}: duplicate window {label!r}. Use a unique label for each window.")
            first = _window_period(periods, row[start], start_location, iso_only=iso_only)
            last = _window_period(periods, row[end], end_location, iso_only=iso_only)
            if first == 0:
                raise ValueError(f"{start_location}: no earlier period for training. Use a later panel period.")
            if baseline is not None and baseline >= first:
                raise ValueError(f"{start_location}: holdout must start after --log-index. "
                                 "Use a base period from the training rows.")
            if last < first:
                raise ValueError(f"{end_location}: end comes before start. Use the start period or a later period.")
            if last >= fit_count:
                raise ValueError(f"{end_location}: end comes after --fit-end. Use a period on or before --fit-end.")
            window = _Window(label, first, last)
            if windows and len(window.rows()) != len(windows[0].rows()):
                raise ValueError(f"{end_location}: all holdout windows must cover the same number of panel rows. "
                                 f"Choose dates that cover {len(windows[0].rows())} rows, including both ends.")
            if first == 1:
                _warn_one_row_holdout(f"{path}: {start_location}", f"Holdout {label!r}")
            seen.add(label)
            windows.append(window)
        if not windows:
            raise ValueError(f"line {header_line + 1}, column {label_column + 1} ({header[label_column]!r}): "
                             "add at least one holdout window.")
    return windows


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
            raise ValueError(f"{option}: {error}") from error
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
    exact_weights: RationalVector | None, *, treated_unit: str, units: str,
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

    handle = path.open("x", newline="", encoding="utf-8-sig")
    try:
        with handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(("period", "phase", "treated", "synthetic", "gap", "treated_unit", "units"))
            for i, period in enumerate(periods):
                phase = "fit" if i < fit_count else "post" if i in post else "unused"
                writer.writerow((period, phase, observed[i], synthetic[i], gaps[i], treated_unit, units))
    except OSError:
        with suppress(OSError):
            path.unlink()
        raise


def _scenario_number(value: float) -> str:
    magnitude = abs(value)
    precision = ".3g" if 0 < magnitude < 0.05 or magnitude >= 1e9 else ".1f"
    return format(value, precision)


@dataclass(frozen=True)
class _Scenario:
    radius: float
    low: float
    high: float
    error: float | None
    window: _Window | None
    threshold: float | str | None

    @property
    def includes_zero(self) -> bool:
        return self.low <= 0 <= self.high


def _markdown_label(value: str | float) -> str:
    label = escape(" ".join(str(value).splitlines()) or "None", quote=False)
    return re.sub(r"([\\|\x60*_\[\]~])", r"\\\1", label)


def _write_scenarios(
    path: Path, settings: dict[str, str | float | None],
    scenarios: list[_Scenario], periods: list[str], windows: list[_Window],
    *, panel_name: str, best_error: float, series_path: Path | None,
) -> None:
    errors = {row.error for row in scenarios if row.error is not None}
    has_holdout = "Holdout mean gap" in settings
    extended = bool(errors or windows or has_holdout)
    headers = ["Spillover cap per donor", "Lowest gap", "Highest gap", "Includes zero"]
    window_thresholds = bool(windows and scenarios[0].threshold is not None)
    if window_thresholds:
        headers.append(_THRESHOLD_HEADER)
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
                if extended or series_path is not None:
                    with suppress(PackageNotFoundError):
                        notes["scfrontier version"] = version("scfrontier")
                if windows:
                    notes["Post windows"] = ", ".join(
                        f"{window.label} ({periods[window.first]} to {periods[window.last]})" for window in windows
                    )
                if len(errors) == 1:
                    notes["Prediction error"] = next(iter(errors))
                if has_holdout:
                    notes["Holdout mean gap"] = _number(float(notes["Holdout mean gap"]), signed=True)
                del notes["Scale"]
                cap = notes.pop("Fit error cap")
                fit_error = _scenario_number(best_error)
                notes["Largest absolute pre-period error"] = f"{fit_error} at the best fit, {cap} allowed"
                for name, value in notes.items():
                    if value is not None:
                        handle.write(f"- **{name}** {_markdown_label(value)}\n")
                handle.write("\nThe gap averages the observed minus the spillover-adjusted synthetic outcome "
                             "over the post periods. ")
                if errors:
                    handle.write("Each prediction error amount widens the gap by that amount in both directions. ")
                else:
                    handle.write("The calculation assumes the corrected comparison predicts the untreated outcome "
                                 "without error. ")
                handle.write("Bounds are rounded for display.\n")
                if has_holdout:
                    handle.write("\nThe holdout mean gap is observed minus synthetic, using one best fit from before "
                                 "the holdout. Use it as a reference when choosing a prediction error amount.\n")

                alignment = ["---:", "---:", "---:", "---"]
                if window_thresholds:
                    alignment.append("---:")
                if len(errors) > 1:
                    headers.insert(1, "Prediction error")
                    alignment.insert(1, "---:")
                if windows:
                    headers.insert(0, "Window")
                    alignment.insert(0, "---")
                handle.write("\n| " + " | ".join(headers) + " |\n")
                handle.write("| " + " | ".join(alignment) + " |\n")
                for row in scenarios:
                    cells = [str(row.radius), _scenario_number(row.low), _scenario_number(row.high),
                             "Yes" if row.includes_zero else "No"]
                    if len(errors) > 1:
                        cells.insert(1, str(row.error))
                    if row.window is not None:
                        cells.insert(0, _markdown_label(row.window.label))
                    if window_thresholds:
                        cells.append(str(row.threshold))
                    handle.write("| " + " | ".join(cells) + " |\n")
            else:
                if extended or "Long CSV filter" in settings:
                    settings = {"Input file": panel_name, **settings}
                    with suppress(PackageNotFoundError):
                        settings["scfrontier version"] = version("scfrontier")
                fields = {name: value for name, value in settings.items() if value is not None and value != ""}
                window_headers = ("Window", "Post start", "Post end") if windows else ()
                if errors:
                    headers.insert(1, "Prediction error")
                writer = csv.writer(handle)
                writer.writerow((*window_headers, *fields, *headers))
                for row in scenarios:
                    cells = [row.radius, row.low, row.high, "Yes" if row.includes_zero else "No"]
                    if errors:
                        cells.insert(1, row.error)
                    if window_thresholds:
                        cells.append(row.threshold)
                    keys = () if row.window is None else (row.window.label, periods[row.window.first],
                                                          periods[row.window.last])
                    writer.writerow((*keys, *fields.values(), *cells))
    except OSError:
        with suppress(OSError):
            path.unlink()
        raise


def _write_holdouts(
    path: Path, periods: list[str], checks: list[tuple[_Window, float]],
    notes: dict[str, str], *, treated_unit: str, units: str,
) -> None:
    headers = ("Window", "Training ends", "Holdout start", "Holdout end", "Mean gap", "Absolute mean gap")
    markdown = path.suffix.lower() == ".md"
    try:
        handle = path.open("x", newline="", encoding="utf-8" if markdown else "utf-8-sig")
    except FileExistsError as error:
        raise ValueError(f"{path}: file already exists. Choose a new output path.") from error
    try:
        with handle:
            if markdown:
                handle.write("# Historical holdout gaps\n\n")
                for key, value in notes.items():
                    handle.write(f"- **{key}** {_markdown_label(value)}\n")
                handle.write("\nMean gap is observed minus synthetic, averaged across the holdout. "
                             "Use these checks to choose which prediction error amounts to test.\n\n")
                handle.write("| " + " | ".join(headers) + " |\n")
                handle.write("| --- | --- | --- | --- | ---: | ---: |\n")
            else:
                writer = csv.writer(handle)
                writer.writerow(("Treated unit", *headers, "Units"))
            for window, gap in checks:
                keys = (window.label, periods[window.first - 1], periods[window.first], periods[window.last])
                if markdown:
                    cells = (*map(_markdown_label, keys), _number(gap, signed=True), _number(abs(gap)))
                    handle.write("| " + " | ".join(cells) + " |\n")
                else:
                    writer.writerow((treated_unit, *keys, gap, abs(gap), units))
    except OSError:
        with suppress(OSError):
            path.unlink()
        raise


def _number(value: float, *, signed: bool = False) -> str:
    sign = "+" if signed else ""
    precision = ".3g" if 0 < abs(value) < 0.0005 else ".3f"
    return format(value, sign + precision)


def _spillover_cap(value: float) -> str:
    amount = Decimal(str(value))
    precision = ".3g" if amount < Decimal("0.001") else ".3f"
    with localcontext() as context:
        # Keep the solver's cap sufficient at the displayed precision.
        context.rounding = ROUND_CEILING
        return format(amount, precision)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="scfrontier",
        description="Fit a synthetic control from a panel CSV and report how much spillover "
                    "onto the donors would be needed to bring the estimated gap to zero.",
    )
    parser.add_argument("panel", type=Path,
                        help="wide panel CSV, or a long CSV with --long")
    parser.add_argument("--long", action=_StoreOnce, metavar="UNIT,PERIOD,VALUE",
                        help="read one observation per unit and period using these three CSV column names")
    parser.add_argument("--long-decimal-comma", action="store_true",
                        help="with --long, read semicolon-separated fields and decimal-comma outcomes")
    parser.add_argument("--long-day-first", action="store_true",
                        help="with --long, read DD/MM/YYYY dates and use YYYY-MM-DD period labels")
    parser.add_argument("--long-filter", action="append", nargs=2, metavar=("COLUMN", "VALUE"),
                        help="with --long, keep rows matching this value exactly. Repeat for another column")
    parser.add_argument("--sort-periods", action="store_true",
                        help="sort a wide panel by its YYYY-MM or YYYY-MM-DD period column")
    parser.add_argument("--treated", action=_StoreOnce, required=True, help="name of the treated unit")
    parser.add_argument("--fit-end", action=_StoreOnce, required=True,
                        help="last period used to fit the weights, or last eligible period for --holdout-windows")
    post_input = parser.add_mutually_exclusive_group(required=True)
    post_input.add_argument("--post", nargs="+", action="extend",
                            help="distinct periods after --fit-end, averaged for the outcome")
    post_input.add_argument("--windows", action=_StoreOnce, type=Path, metavar="CSV",
                            help="read quarter, post_start, and post_end for a combined scenario table")
    post_input.add_argument("--holdout-windows", action=_StoreOnce, type=Path, metavar="CSV",
                            help="read window, holdout_start, and holdout_end for a historical holdout table")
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
    parser.add_argument("--holdout", action=_StoreOnce, nargs=2, metavar=("START", "END"),
                        help="report the mean gap in these pre-policy periods using a fit from before START")
    parser.add_argument("--prediction-errors", action=_StoreOnce, type=float, nargs="+", metavar="ERROR",
                        help="symmetric prediction error amounts to compare in a scenario table")
    parser.add_argument("--export-series", action=_StoreOnce, type=Path, metavar="PATH",
                        help="write one best fit to a new CSV, marking periods from --post or --windows")
    parser.add_argument("--export-scenarios", action=_StoreOnce, type=Path, metavar="PATH",
                        help="write a new CSV or Markdown table for --spillover-caps")
    parser.add_argument("--include-threshold", action="store_true",
                        help="include the minimum spillover cap for zero in each exported scenario window")
    parser.add_argument("--export-holdouts", action=_StoreOnce, type=Path, metavar="PATH",
                        help="write a new CSV or Markdown table for --holdout-windows")
    parser.add_argument("--details", action="store_true", help="list all donors, including those with zero weight")
    args = parser.parse_args(argv)
    if args.sort_periods and args.long is not None:
        parser.error("--sort-periods is for wide panels. Long CSVs with calendar dates are sorted automatically.")
    if args.long_decimal_comma and args.long is None:
        parser.error("--long-decimal-comma requires --long")
    if args.long_day_first and args.long is None:
        parser.error("--long-day-first requires --long")
    if args.long_filter is not None:
        if args.long is None:
            parser.error("--long-filter requires --long")
        if any(not name.strip() or not value.strip() for name, value in args.long_filter):
            parser.error("--long-filter requires a column name and a nonblank value")
    scenario_path = args.export_scenarios
    series_path = args.export_series
    holdout_path = args.export_holdouts
    if (args.holdout_windows is None) != (holdout_path is None):
        parser.error("use --holdout-windows and --export-holdouts together")
    if holdout_path is not None:
        for option, value in (("--holdout", args.holdout), ("--prediction-errors", args.prediction_errors),
                              ("--spillover-caps", args.spillover_caps), ("--export-scenarios", scenario_path),
                              ("--export-series", series_path), ("--slack", args.slack), ("--fit-cap", args.fit_cap),
                              ("--decline", args.decline), ("--rise", args.rise), ("--details", args.details or None)):
            if value is not None:
                parser.error(f"{option} is for post-policy analysis. Remove it when using --holdout-windows.")
        if holdout_path.suffix.lower() not in (".csv", ".md"):
            parser.error("--export-holdouts: use a .csv or .md path")
        if args.log_index is None and not (args.units and args.units.strip()):
            parser.error("set --units for a holdout table on the original scale")
    for option, value in (("--windows", args.windows), ("--holdout", args.holdout),
                          ("--prediction-errors", args.prediction_errors)):
        if value is not None and scenario_path is None:
            parser.error(f"{option} requires --spillover-caps and --export-scenarios")
    if (args.spillover_caps is None) != (scenario_path is None):
        parser.error("use --spillover-caps and --export-scenarios together")
    if args.prediction_errors is not None:
        if any(not math.isfinite(error) or error < 0 for error in args.prediction_errors):
            parser.error("--prediction-errors must be zero or positive and finite")
        if len(set(args.prediction_errors)) != len(args.prediction_errors):
            parser.error("list each --prediction-errors amount once")
    if args.include_threshold:
        if scenario_path is None or (args.post is None and args.windows is None):
            parser.error("--include-threshold requires --post and --export-scenarios "
                         "(or use --windows in place of --post)")
        if any(args.prediction_errors or []):
            parser.error("--include-threshold requires zero prediction error. Use --prediction-errors 0 or omit it.")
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
    series_units = units_label.strip() or "outcome units"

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
        long_source = None
        if args.fit_cap is not None and (not math.isfinite(args.fit_cap) or args.fit_cap < 0):
            raise ValueError("--fit-cap must be zero or positive and finite")
        try:
            if args.long is None:
                periods, units, panel_columns, values = _read_panel(
                    args.panel, row_lines, select_units if filtering else None,
                    scenario_dates=scenario_path is not None or holdout_path is not None, sort_periods=args.sort_periods,
                )
            else:
                periods, units, panel_columns, values, long_source = _read_long_panel(
                    args.panel, args.long, row_lines, select_units, row_filters=args.long_filter or (),
                    decimal_comma=args.long_decimal_comma, day_first=args.long_day_first,
                )
        except UnicodeDecodeError as error:
            layout = ("one row per period and one numeric column per unit" if args.long is None
                      else "one observation per unit and period")
            raise ValueError(
                f"{args.panel}: Could not read the panel as UTF-8. Save the panel as a UTF-8 CSV with {layout}."
            ) from error
        except ValueError as error:
            raise ValueError(f"{args.panel}: {error}") from error
        period_column = 1 if long_source is None else long_source.period_column
        if holdout_path is not None:
            fit_count = _window_period(periods, args.fit_end, f"{args.panel}: column {period_column} (--fit-end)",
                                       iso_only=args.long_day_first) + 1
        elif args.fit_end not in periods:
            same_month = [period for period in periods
                          if period[:7] == args.fit_end and _ISO_PERIOD.fullmatch(period)]
            example = same_month[0] if len(same_month) == 1 else periods[0]
            raise ValueError(f"{args.panel}: column {period_column}: --fit-end period {args.fit_end!r} is not in the panel. "
                             f"Use an exact period label, such as {example!r}.")
        else:
            fit_count = periods.index(args.fit_end) + 1
        windows = []
        if holdout_path is None:
            if args.windows is not None:
                try:
                    windows = _read_windows(args.windows, periods, fit_count, iso_only=args.long_day_first)
                except ValueError as error:
                    raise ValueError(f"{args.windows}: {error}") from error
                post = list(windows[0].rows())
            else:
                post = [_index(periods, label, "period") for label in args.post]
            post_rows = set(post)
            if min(post) < fit_count:
                raise ValueError("post periods must come after --fit-end")
            if len(post_rows) != len(post):
                raise ValueError("list each --post period once")
            # Keep the first window as the first scenario. The series marks every window.
            post_rows.update(row for window in windows[1:] for row in window.rows())
        holdout = None
        if args.holdout is not None:
            first = _window_period(periods, args.holdout[0], "--holdout START", iso_only=args.long_day_first)
            last = _window_period(periods, args.holdout[1], "--holdout END", iso_only=args.long_day_first)
            if first == 0 or not first <= last < fit_count:
                raise ValueError("--holdout must leave at least one earlier period for training. "
                                 "Choose START at or before END and END on or before --fit-end.")
            holdout = range(first, last + 1)
        baseline = None
        if args.log_index is not None:
            baseline = (_index(periods, args.log_index, "period") if holdout_path is None else
                        _window_period(periods, args.log_index, f"{args.panel}: column {period_column} (--log-index)",
                                       iso_only=args.long_day_first))
            if baseline >= fit_count:
                raise ValueError("--log-index period must be on or before --fit-end")
            if holdout is not None and baseline >= holdout.start:
                raise ValueError("--log-index period must come before --holdout START. "
                                 "Use a base period from the training rows.")
            invalid = values <= 0
            if invalid.any():
                row, column = np.unravel_index(invalid.argmax(), values.shape)
                if long_source is not None:
                    raise ValueError(f"{args.panel}: line {long_source.value_lines[row][column]}, "
                                     f"column {long_source.value_column} ({long_source.headers[2]!r}): "
                                     "use a positive value or omit --log-index.")
                source_column = panel_columns[column]
                location = f"{args.panel}: " if new_report or scenario_path is not None or holdout_path is not None else ""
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

        observed = values[:, treated]
        donor_values = values[:, columns]

        def window_model(
            training_count: int, rows: Sequence[int], offset: Fraction = Fraction(0),
        ) -> tuple[SyntheticControl, Fraction, RationalVector]:
            # Form the gap from exact means so rounding two large levels cannot erase it.
            outcome = [mean(rational(column)) for column in values[list(rows)].T]
            treated_outcome = outcome[treated] + offset
            donor_outcome = tuple(outcome[column] for column in columns)
            try:
                model = SyntheticControl(observed[:training_count], donor_values[:training_count],
                                         treated_outcome, donor_outcome)
            except _OutcomeRangeError as error:
                if long_source is None:
                    raise
                row = rows[0] if error.fit_row is None else error.fit_row
                donor_line = long_source.value_lines[row][columns[error.donor]]
                treated_line = long_source.value_lines[row][treated]
                column = long_source.value_column
                header = long_source.headers[2]
                phase = "post-period" if error.fit_row is None else "fit-period"
                reason = "is too small to represent" if error.too_small else "exceeds floating-point range"
                scale = "larger" if error.too_small else "smaller"
                mean_note = (" The lines shown contribute to the post-period means."
                             if error.fit_row is None and len(rows) > 1 else "")
                raise ValueError(f"{args.panel}: line {donor_line}, column {column} ({header!r}): "
                                 f"{phase} difference {reason} for donor {donors[error.donor]!r} "
                                 f"and treated unit {args.treated!r} (line {treated_line}, column {column})."
                                 f"{mean_note} Rescale the outcome values so their magnitudes are {scale}.") from error
            return model, treated_outcome, donor_outcome

        def mean_holdout_gap(rows: range) -> float:
            check, held_observed, held_donors = window_model(rows.start, rows)
            weights = check.fit()[1]
            shares = check._exact_minimax[1] if check._exact is not None else rational(weights)
            return float(fitted_outcome(held_observed, held_donors, shares)[1])

        try:
            if holdout_path is not None:
                try:
                    holdout_windows = _read_holdout_windows(args.holdout_windows, periods, fit_count, baseline,
                                                            iso_only=args.long_day_first)
                except UnicodeDecodeError as error:
                    raise ValueError(f"{args.holdout_windows}: Could not read the windows as UTF-8. "
                                     "Save the window file as a UTF-8 CSV.") from error
                except ValueError as error:
                    raise ValueError(f"{args.holdout_windows}: {error}") from error
                checks = [(window, mean_holdout_gap(window.rows())) for window in holdout_windows]
                notes = {
                    "Panel file": args.panel.name,
                    "Holdout windows file": args.holdout_windows.name,
                    "Treated unit": units[source_treated],
                    "Units": series_units,
                    "Training starts": periods[0],
                    "Last eligible holdout period": periods[fit_count - 1],
                    "Fit rule": "Use all earlier rows and minimize the largest absolute training gap.",
                    "Donors": _donor_names(donors),
                }
                if baseline is not None:
                    notes["Log index base period"] = periods[baseline]
                with suppress(PackageNotFoundError):
                    notes["scfrontier version"] = version("scfrontier")
                _write_holdouts(holdout_path, periods, checks, notes,
                                treated_unit=units[source_treated], units=series_units)
                largest = max(abs(gap) for _, gap in checks)
                window_count = "1 holdout window" if len(checks) == 1 else f"{len(checks)} holdout windows"
                print(f"Largest absolute mean gap across {window_count}: {_number(largest)} {series_units}.")
                print(f"Wrote holdout table to {holdout_path}")
                if long_source is not None:
                    long_source.report()
                return 0
            model, treated_outcome, donor_outcome = window_model(fit_count, post)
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
                return 1
            exact_weights = None
            if model._exact is not None and (scenario_path is None or series_path is not None):
                exact_weights = model._exact_minimax[1]
            if scenario_path is not None:
                scenarios: list[_Scenario] = []
                for i, window in enumerate(windows or [None]):
                    window_fit = model
                    zero_bounds = low, high
                    scenario_rows = post if window is None else window.rows()
                    if i > 0 and window is not None:
                        window_fit, _, _ = window_model(fit_count, scenario_rows)
                        zero_bounds = window_fit.gap_range(solver_cap)
                    threshold = None
                    if args.include_threshold:
                        radius_for_zero = window_fit.breakdown(solver_cap, lower_exposure=down, upper_exposure=up).radius
                        threshold = "No finite cap" if radius_for_zero is None else float(radius_for_zero)
                    for radius in args.spillover_caps:
                        lower, upper = zero_bounds
                        if radius:
                            lower, upper = window_fit.gap_range(solver_cap, radius, lower_exposure=down, upper_exposure=up)
                        for error in args.prediction_errors or [None]:
                            widened_low, widened_high = lower, upper
                            if error:
                                widened_low, widened_high = lower - error, upper + error
                                # Near cancellation, shift the exact treated mean before solving
                                # so rounding the original bounds cannot change the zero decision.
                                if abs(widened_low) <= ROUNDING * error:
                                    shifted, _, _ = window_model(fit_count, scenario_rows, -Fraction(error))
                                    widened_low, _ = shifted.gap_range(solver_cap, radius, down, up)
                                if abs(widened_high) <= ROUNDING * error:
                                    shifted, _, _ = window_model(fit_count, scenario_rows, Fraction(error))
                                    _, widened_high = shifted.gap_range(solver_cap, radius, down, up)
                            if not math.isfinite(widened_low) or not math.isfinite(widened_high):
                                raise ValueError("--prediction-errors: widened bounds exceed floating-point range. "
                                                 "Rescale the outcomes, fit and spillover settings, and error amounts.")
                            scenarios.append(_Scenario(radius, widened_low, widened_high, error, window, threshold))
                settings = {
                    "Treated unit": units[source_treated],
                    "Fit start": periods[0],
                    "Fit end": periods[fit_count - 1],
                    "Post periods": None if windows else _donor_names([periods[i] for i in post]),
                    "Units": units_label.strip(),
                    "Fit error cap": cap,
                    "Fit slack": args.slack if args.fit_cap is None else None,
                    "Scale": "log index" if args.log_index is not None else "original",
                    "Index base period": args.log_index,
                    "Donors": _donor_names(donors),
                    "Donors allowed to rise": _donor_names([name for name, allowed in zip(donors, up) if allowed]),
                    "Donors allowed to decline": _donor_names([name for name, allowed in zip(donors, down) if allowed]),
                }
                if args.include_threshold and not windows:
                    settings[_THRESHOLD_HEADER] = scenarios[0].threshold
                if long_source is not None and long_source.filter_description is not None:
                    settings["Long CSV filter"] = long_source.filter_description
                if args.windows is not None:
                    settings["Post windows file"] = args.windows.name
                holdout_gap = None
                if holdout is not None:
                    holdout_gap = mean_holdout_gap(holdout)
                    if holdout.start == 1:
                        location = (f"{args.panel}: line {row_lines[holdout.start]}, "
                                    f"column {period_column} (--holdout START)")
                        _warn_one_row_holdout(location, "Holdout")
                    settings.update({
                        "Holdout training ends": periods[holdout.start - 1],
                        "Holdout start": periods[holdout.start],
                        "Holdout end": periods[holdout.stop - 1],
                        "Holdout mean gap": holdout_gap,
                    })
            else:
                gap = (float(fitted_outcome(treated_outcome, donor_outcome, exact_weights)[1])
                       if exact_weights is not None else model.gap(weights))
                result = model.breakdown(solver_cap, lower_exposure=down, upper_exposure=up)
        except OverflowError as error:
            raise ValueError("The calculated fit, gap, or spillover exceeds floating-point range. "
                             "Rescale the outcome values and --slack to reduce their magnitude.") from error
        except RuntimeError as error:
            message = str(error).rstrip(".")
            raise ValueError(f"{message}. Rescale outcome values and --slack together and try again.") from error
        if scenario_path is not None:
            _write_scenarios(scenario_path, settings, scenarios, periods, windows, panel_name=args.panel.name,
                             best_error=best_error, series_path=series_path)
        if series_path is not None:
            try:
                _write_series(series_path, periods, observed, donor_values, weights, fit_count, post_rows,
                              row_lines, exact_weights, treated_unit=units[source_treated], units=series_units)
            except (ValueError, OSError):
                if scenario_path is not None:
                    with suppress(OSError):
                        scenario_path.unlink()
                raise
        if scenario_path is not None:
            count = sum(row.includes_zero for row in scenarios)
            if windows or len(args.prediction_errors or []) > 1:
                print(f"Zero is possible in {count} of {len(scenarios)} scenarios.")
            else:
                print(f"Zero is possible at {count} of {len(scenarios)} spillover caps.")
            if holdout_gap is not None:
                print(f"Holdout mean gap: {_number(holdout_gap, signed=True)} {series_units}.")
            print(f"Wrote scenarios to {scenario_path}")
            if series_path is not None:
                print(f"Wrote series for one best fit to {series_path}")
            if long_source is not None:
                long_source.report()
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
        radius = _spillover_cap(result.radius)
        print(f"Allowing spillover of up to {radius} {units_label} per donor "
              "makes a zero gap possible.")
    else:
        print("No spillover in the allowed directions brings the gap to zero.")
    if new_report:
        print(f"Donors: {_donor_names(donors)}")
    print(f"Pre-period fit cap: {_number(cap)}")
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
    if long_source is not None:
        long_source.report()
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
        rising = math.copysign(1.0, result.gap) < 0
        direction, sign, exposure = ("rise", 1, up) if rising else ("decline", -1, down)
        change = max(
            sign * (after - mean(rational(before)))
            for before, after, allowed in zip(donor_values[:fit_count].T, donor_outcome, exposure, strict=True)
            if allowed
        )
        if change <= 0:
            movement = "upward" if rising else "downward"
            print(f"Erasing the gap requires {movement} donor spillover, and none of the donors "
                  f"allowed to {direction} moved that way between fit- and post-period averages.")
        else:
            observed_change = Decimal(change.numerator) / Decimal(change.denominator)
            precision = ".3g" if observed_change < Decimal("0.001") else ".3f"
            change_label = format(observed_change, precision)
            if Decimal(radius) == Decimal(change_label) or math.isclose(
                result.radius, float(observed_change), rel_tol=ROUNDING,
            ):
                comparison = "about the same as"
            else:
                comparison = "below" if result.radius < change else "above"
            print(f"The spillover needed to erase the gap is {comparison} the largest observed {direction} "
                  f"({change_label} {series_units}) among donors allowed to {direction}, "
                  "based on fit- and post-period averages.")
    return 0


def entrypoint() -> int:
    # Keep the console encoding and escape labels it cannot represent.
    if isinstance(sys.stdout, TextIOWrapper) and sys.stdout.errors in {"strict", "surrogateescape"}:
        sys.stdout.reconfigure(errors="backslashreplace")
    return main()


if __name__ == "__main__":
    raise SystemExit(entrypoint())
