"""Rational vertex enumeration for small synthetic-control polytopes."""

from fractions import Fraction
from itertools import combinations
from math import inf, isfinite, nextafter
from typing import Iterable, Iterator

import numpy as np
from numpy.typing import NDArray

RationalVector = tuple[Fraction, ...]
Constraint = tuple[RationalVector, Fraction]


def rational(values: Iterable[float]) -> RationalVector:
    return tuple(Fraction(float(value)) for value in values)


def dot(left: RationalVector, right: RationalVector) -> Fraction:
    return sum((a * b for a, b in zip(left, right, strict=True)), Fraction(0))


def solve_linear(rows: tuple[Constraint, ...]) -> RationalVector | None:
    matrix = [list(coefficients) + [limit] for coefficients, limit in rows]
    dimension = len(rows)
    for column in range(dimension):
        pivot = next((i for i in range(column, dimension) if matrix[i][column]), None)
        if pivot is None:
            return None
        matrix[column], matrix[pivot] = matrix[pivot], matrix[column]
        leading = matrix[column][column]
        matrix[column] = [value / leading for value in matrix[column]]
        for i, row in enumerate(matrix):
            if i != column and row[column]:
                factor = row[column]
                matrix[i] = [a - factor * b for a, b in zip(row, matrix[column], strict=True)]
    return tuple(row[-1] for row in matrix)


def _vertices(
    nonnegative: int, inequalities: Iterable[Constraint], equalities: tuple[Constraint, ...],
) -> Iterator[RationalVector]:
    bounds = tuple(inequalities) + tuple(
        (tuple(Fraction(-1 if j == i else 0) for j in range(nonnegative)), Fraction(0))
        for i in range(nonnegative)
    )
    for active in combinations(bounds, nonnegative - len(equalities)):
        point = solve_linear(equalities + active)
        if point is not None and all(dot(row, point) <= limit for row, limit in bounds):
            yield point


class ExactWeights:
    """Original-unit LPs over the binary floating-point inputs, as rationals."""

    def __init__(self, residuals: NDArray[np.float64], gaps: NDArray[np.float64]) -> None:
        self.rows = tuple(rational(row) for row in residuals)
        self.rows += tuple(tuple(-value for value in row) for row in self.rows)
        self.gaps = rational(gaps)
        self.n = len(self.gaps)
        self.ones = (Fraction(1),) * self.n

    def weights(self, tolerance: float) -> tuple[RationalVector, ...]:
        limit = Fraction(tolerance)
        vertices = tuple(_vertices(self.n, ((row, limit) for row in self.rows), ((self.ones, Fraction(1)),)))
        if not vertices:
            raise ValueError("No weights meet the requested fit tolerance")
        return vertices

    def fit(self, require_zero: bool = False) -> RationalVector | None:
        equalities = ((self.ones + (Fraction(0),), Fraction(1)),)
        if require_zero and any(self.gaps):
            if min(self.gaps) > 0 or max(self.gaps) < 0:
                return None
            equalities += ((self.gaps + (Fraction(0),), Fraction(0)),)
        vertices = _vertices(
            self.n + 1, ((row + (Fraction(-1),), Fraction(0)) for row in self.rows), equalities,
        )
        return min(vertices, key=lambda point: point[-1], default=None)


def float_ceiling(value: Fraction) -> float:
    """Return a representable upper endpoint for a nonnegative rational."""
    try:
        nearest = float(value)
    except OverflowError as error:
        raise RuntimeError("The exact optimum exceeds floating-point range") from error
    if Fraction(nearest) < value:
        nearest = nextafter(nearest, inf)
    if not isfinite(nearest):
        raise RuntimeError("The exact optimum exceeds floating-point range")
    return nearest


def certify_dual(
    costs: NDArray[np.float64], rows: NDArray[np.float64], dual: NDArray[np.float64],
    weights: NDArray[np.float64], reduced_costs: NDArray[np.float64], allowance: float,
) -> bool:
    """Repair a sparse dual certificate exactly when cancellation limits floating point."""
    support = np.flatnonzero(dual < 0)
    if len(support) > 5:
        return False
    objective = rational(costs)
    active_rows = tuple(rational(row) for row in rows[support])
    columns = tuple(zip(*active_rows, strict=True)) if active_rows else ((),) * len(objective)
    primal = dot(objective, rational(weights))
    target = primal - Fraction(allowance)
    if not len(support):
        return min(objective) >= target
    # Complementary slackness singles out positive weights. Close reduced costs
    # supply additional candidates when the primal vertex is degenerate.
    order = sorted(range(len(weights)), key=lambda j: (weights[j] <= 0, reduced_costs[j]))
    for tight in combinations(order[:len(support) + 4], len(support) + 1):
        solution = solve_linear(tuple((columns[j] + (Fraction(1),), objective[j]) for j in tight))
        if solution is None or any(price > 0 for price in solution[:-1]):
            continue
        bound = min(cost - dot(column, solution[:-1]) for cost, column in zip(objective, columns, strict=True))
        if bound >= target:
            return True
    return False
