"""Rational vertex enumeration for small synthetic-control polytopes."""

from fractions import Fraction
from itertools import combinations
from math import comb, inf, isfinite, nextafter
from typing import Iterable, Iterator

import numpy as np
from numpy.typing import NDArray

RationalVector = tuple[Fraction, ...]
Constraint = tuple[RationalVector, Fraction]


class InfeasibleFitError(ValueError):
    """No donor weights satisfy the requested pre-period fit tolerance."""


def rational(values: Iterable[float | Fraction]) -> RationalVector:
    return tuple(value if isinstance(value, Fraction) else Fraction(float(value)) for value in values)


def dot(left: RationalVector, right: RationalVector) -> Fraction:
    return sum((a * b for a, b in zip(left, right, strict=True)), Fraction(0))


def fitted_outcome(
    treated: Fraction, donors: RationalVector, weights: RationalVector,
) -> tuple[Fraction, Fraction]:
    synthetic = dot(donors, weights) / sum(weights)
    return synthetic, treated - synthetic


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

    def __init__(
        self, treated_pre: NDArray[np.float64], donor_pre: NDArray[np.float64],
        treated_post: float | Fraction, donor_post: Iterable[float | Fraction],
    ) -> None:
        residuals = (tuple(value - target for value in rational(row))
                     for target, row in zip(rational(treated_pre), donor_pre, strict=True))
        self.rows = tuple(dict.fromkeys(row for row in residuals if any(row)))
        self.fit_rows = len(self.rows)
        self.rows += tuple(tuple(-value for value in row) for row in self.rows)
        target = Fraction(treated_post)
        self.gaps = tuple(target - value for value in rational(donor_post))
        self.n = len(self.gaps)
        self.ones = (Fraction(1),) * self.n

    def can_enumerate_weights(self) -> bool:
        """Keep numerical fallback bounded on large panels."""
        return self.fit_rows <= 1 or comb(len(self.rows) + self.n, self.n - 1) <= 6000

    def zero_gap_weights(self) -> tuple[RationalVector, ...]:
        return tuple(self._simplex_slice(self.gaps, Fraction(0)))

    def pre_error(self, weights: RationalVector) -> Fraction:
        return max((dot(row, weights) for row in self.rows), default=Fraction(0))

    def _simplex_slice(self, values: RationalVector, cap: Fraction) -> Iterator[RationalVector]:
        """Vertices of the simplex cut by one two-sided linear restriction."""
        zero = Fraction(0)
        one = Fraction(1)
        for j, value in enumerate(values):
            if abs(value) <= cap:
                yield tuple(one if i == j else zero for i in range(self.n))
        # A new vertex lies where a simplex edge crosses one of the two faces.
        for limit in ((-cap, cap) if cap else (zero,)):
            below = [i for i, value in enumerate(values) if value < limit]
            above = [i for i, value in enumerate(values) if value > limit]
            for left in below:
                for right in above:
                    right_weight = (limit - values[left]) / (values[right] - values[left])
                    weights = [zero] * self.n
                    weights[left], weights[right] = one - right_weight, right_weight
                    yield tuple(weights)

    def weights(self, tolerance: float | Fraction) -> tuple[RationalVector, ...]:
        limit = Fraction(tolerance)
        if self.fit_rows <= 1:
            row = self.rows[0] if self.rows else (Fraction(0),) * self.n
            vertices = tuple(self._simplex_slice(row, limit))
        else:
            vertices = tuple(_vertices(self.n, ((row, limit) for row in self.rows), ((self.ones, Fraction(1)),)))
        if not vertices:
            raise InfeasibleFitError("No weights meet the requested fit tolerance")
        return vertices

    def fit(self, require_zero: bool = False) -> RationalVector | None:
        if self.fit_rows <= 1:
            fit_row = self.rows[0] if self.rows else (Fraction(0),) * self.n
            gap_row = self.gaps if require_zero else (Fraction(0),) * self.n
            vertices = tuple(self._simplex_slice(gap_row, Fraction(0)))
            if not vertices:
                return None
            scored = [(dot(fit_row, w), w) for w in vertices]
            lower, low_weights = min(scored, key=lambda item: item[0])
            upper, high_weights = max(scored, key=lambda item: item[0])
            if lower < 0 < upper:
                share = -lower / (upper - lower)
                weights = tuple(a + share * (b - a) for a, b in zip(low_weights, high_weights, strict=True))
                return weights + (Fraction(0),)
            error, weights = min(((lower, low_weights), (upper, high_weights)), key=lambda item: abs(item[0]))
            return weights + (abs(error),)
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


def solve_lp(
    rows: tuple[RationalVector, ...], limits: tuple[Fraction, ...],
    normalizer: RationalVector, costs: RationalVector,
) -> tuple[Fraction, RationalVector] | None:
    """Minimize `costs·x` over `x >= 0`, `rows·x <= limits`, `normalizer·x = 1`.

    A two-phase rational simplex with Bland's rule. All limits must be
    nonnegative. Returns the optimal value and an optimal vertex, or nothing
    when the constraints are inconsistent. The feasible set must be bounded
    in the direction of the objective.
    """
    count, size = len(rows), len(costs)
    zero, one = Fraction(0), Fraction(1)
    if any(limit < 0 for limit in limits):
        raise ValueError("limits must be nonnegative")
    width = size + count + 1  # variables, slacks, one artificial column
    table = [list(row) + [one if i == k else zero for k in range(count)] + [zero, limit]
             for i, (row, limit) in enumerate(zip(rows, limits, strict=True))]
    table.append(list(normalizer) + [zero] * count + [one, one])
    basis = list(range(size, size + count)) + [width - 1]

    def pivot(row: int, column: int) -> None:
        leading = table[row][column]
        table[row] = [value / leading for value in table[row]]
        for i, other in enumerate(table):
            if i != row and other[column]:
                factor = other[column]
                table[i] = [a - factor * b for a, b in zip(other, table[row], strict=True)]
        basis[row] = column

    def optimize(objective: list[Fraction], columns: int) -> None:
        while True:
            reduced = list(objective)
            for i, variable in enumerate(basis):
                if objective[variable]:
                    weight = objective[variable]
                    reduced = [a - weight * b for a, b in zip(reduced, table[i][:-1], strict=True)]
            entering = next((j for j in range(columns) if reduced[j] < 0), None)
            if entering is None:
                return
            ratios = [(table[i][-1] / table[i][entering], basis[i], i)
                      for i in range(len(table)) if table[i][entering] > 0]
            if not ratios:
                raise RuntimeError("The exact linear program is unbounded")
            pivot(min(ratios)[2], entering)

    optimize([zero] * (width - 1) + [one], width)
    last = basis.index(width - 1) if width - 1 in basis else None
    if last is not None:
        if table[last][-1] > 0:
            return None
        column = next((j for j in range(width - 1) if table[last][j]), None)
        if column is None:
            del table[last], basis[last]
        else:
            pivot(last, column)
    optimize(list(costs) + [zero] * (count + 1), width - 1)
    solution = [zero] * size
    for i, variable in enumerate(basis):
        if variable < size:
            solution[variable] = table[i][-1]
    point = tuple(solution)
    return dot(costs, point), point
