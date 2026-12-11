"""Minimax synthetic controls and directional spillover sensitivity."""

from dataclasses import dataclass
from fractions import Fraction
from functools import cached_property
from math import fsum, inf, lcm
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.optimize import OptimizeResult, linprog

from ._exact import (
    ExactWeights, InfeasibleFitError, RationalVector, certify_dual, dot as exact_dot, fitted_outcome,
    float_ceiling, rational, solve_lp,
)

FloatArray = NDArray[np.float64]
Status = Literal["zero", "finite", "wrong_direction", "no_exposure"]
FEASIBILITY_TOL = 1e-9
CHECK_TOL = 1e-8
ROUNDING = 128 * np.finfo(float).eps
# A floating-point answer is kept when an exactly feasible neighbour agrees to this relative size.
STABILITY_TOL = 1e-6
# Largest rational simplex tableau used when floating point cannot settle an answer.
EXACT_LP_CELLS = 6000
# Endpoints that lose this share of their leading bits to cancellation are re-evaluated exactly.
CANCELLATION = 2.0 ** -20


@dataclass(frozen=True)
class Breakdown:
    """First radius admitting zero, with a witness in the original variables.

    A missing radius represents an infinite threshold. Witness fields are absent
    in that case. `spillover` is observed donor outcome minus untreated outcome.
    """

    status: Status
    radius: float | None = None
    weights: FloatArray | None = None
    spillover: FloatArray | None = None
    pre_error: float | None = None
    gap: float | None = None
    correction: float | None = None
    adjusted_gap: float | None = None


class _OutcomeRangeError(ValueError):
    """A donor difference outside the numeric range, identified within the model window."""

    def __init__(self, message: str, donor: int, *, fit_row: int | None = None, too_small: bool = False) -> None:
        super().__init__(message)
        self.donor = donor
        self.fit_row = fit_row
        self.too_small = too_small


def _vector(values: ArrayLike, size: int, name: str) -> FloatArray:
    array = np.asarray(values, dtype=float)
    if array.shape != (size,) or not np.isfinite(array).all():
        raise ValueError(f"{name} must contain {size} finite values")
    return array


def _nonnegative(value: float, name: str) -> float:
    value = float(value)
    if not np.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be finite and nonnegative")
    return value


class _Unstable(RuntimeError):
    """A floating-point answer that an exactly feasible neighbour does not reproduce."""


def _scale(values: FloatArray) -> float:
    magnitudes = np.abs(values)
    largest = float(magnitudes.max())
    if largest == 0:
        return 1.0
    smallest = float(magnitudes[magnitudes > 0].min())
    # Keep nonzero coefficients above HiGHS' matrix cutoff where possible.
    # Leave ordinarily scaled models near one and limit the largest coefficient.
    if smallest / largest >= 1e-8:
        return largest
    return max(smallest, largest / 1e12)


def _solve(
    objective: FloatArray,
    inequalities: FloatArray,
    upper: FloatArray,
    equalities: FloatArray,
    targets: FloatArray,
) -> OptimizeResult | None:
    result = linprog(
        objective, A_ub=inequalities, b_ub=upper, A_eq=equalities, b_eq=targets,
        method="highs", options={"primal_feasibility_tolerance": FEASIBILITY_TOL,
                                 "dual_feasibility_tolerance": FEASIBILITY_TOL},
    )
    if result.status == 2:
        return None
    if not result.success:
        raise RuntimeError(f"HiGHS failed: {result.message}")
    return result


class SyntheticControl:
    """Convex donor weights with a limit on the worst absolute pre-period gap.

    The rows of `donor_pre` are pre-period observations, in the order of
    `treated_pre`. Columns follow `donor_post`. Provide post-period summaries
    in the same units as the pre-period panel. A gap is treated minus synthetic.
    """

    def __init__(
        self, treated_pre: ArrayLike, donor_pre: ArrayLike,
        treated_post: float | Fraction, donor_post: ArrayLike,
    ) -> None:
        pre = np.asarray(donor_pre, dtype=float)
        if pre.ndim != 2 or not all(pre.shape) or not np.isfinite(pre).all():
            raise ValueError("donor_pre must be a nonempty finite month-by-donor matrix")
        months, self.n_donors = pre.shape
        treated = _vector(treated_pre, months, "treated_pre")
        observed_donor = _vector(donor_post, self.n_donors, "donor_post")
        observed_treated = float(treated_post)
        if not np.isfinite(observed_treated):
            raise ValueError("treated_post must be finite")
        exact_means = isinstance(treated_post, Fraction)
        self._treated_post = treated_post if exact_means else Fraction(observed_treated)
        self._donor_post = rational(donor_post if exact_means else observed_donor)
        # On the simplex, centering each row by the treated value preserves the gap.
        with np.errstate(over="ignore"):
            self._residuals = pre - treated[:, None]
            self._gaps = observed_treated - observed_donor
        invalid = ~np.isfinite(self._residuals)
        if invalid.any():
            row, donor = np.unravel_index(invalid.argmax(), invalid.shape)
            raise _OutcomeRangeError("Outcome differences exceed floating-point range", donor, fit_row=row)
        if exact_means:
            exact_gaps = [self._treated_post - value for value in self._donor_post]
            try:
                self._gaps = np.array(exact_gaps, dtype=float)
            except OverflowError as error:
                donor = max(range(self.n_donors), key=lambda index: abs(exact_gaps[index]))
                raise _OutcomeRangeError("The calculated fit, gap, or spillover exceeds floating-point range. "
                                         "Rescale the outcome values and --slack to reduce their magnitude.",
                                         donor) from error
            for donor, (gap, rounded) in enumerate(zip(exact_gaps, self._gaps, strict=True)):
                if gap and rounded == 0:
                    raise _OutcomeRangeError("A nonzero post-period mean gap is too small to represent. "
                                             "Rescale the outcome values so their magnitudes are larger.",
                                             donor, too_small=True)
        invalid = ~np.isfinite(self._gaps)
        if invalid.any():
            raise _OutcomeRangeError("Outcome differences exceed floating-point range", int(invalid.argmax()))
        # Keep uniformly scaled problems near one without losing smaller coefficients
        # when columns have widely different magnitudes.
        self._max_pre_residual = float(np.max(np.abs(self._residuals)))
        self._pre_scale = _scale(self._residuals)
        residuals = self._residuals / self._pre_scale
        self._constraints = np.vstack((residuals, -residuals))
        self._one = np.array([1.0])
        self._pre_outcomes = treated.copy(), pre.copy()
        self._gap_scale = _scale(self._gaps)
        self._exact = None
        self._rational: ExactWeights | None = None
        self._anchor_cache: tuple[FloatArray | None, Fraction | None] | None = None
        # A one-row simplex slice admits a cheap exact solution even for wider
        # panels. Small multi-row problems also allow exact vertex enumeration.
        residual_rows = self._residuals[np.any(self._residuals, axis=1)]
        single = not len(residual_rows) or np.all(residual_rows == residual_rows[0])
        if single or (self.n_donors <= 5 and len(np.unique(residual_rows, axis=0)) <= 3):
            exact = self._exact_inputs()
            if exact.fit_rows <= 1 or (self.n_donors <= 5 and exact.fit_rows <= 3):
                self._exact = exact

    def _exact_inputs(self) -> ExactWeights:
        return ExactWeights(*self._pre_outcomes, self._treated_post, self._donor_post)

    def _bounded_exact(self) -> ExactWeights | None:
        exact = self._exact_inputs()
        return exact if exact.can_enumerate_weights() else None

    def _weights(self, weights: ArrayLike, size: int | None = None) -> FloatArray:
        w = _vector(weights, self.n_donors if size is None else size, "weights")
        if np.any(w < 0) or np.any(w > 1 + CHECK_TOL):
            raise ValueError("weights must be nonnegative and sum to one")
        total = fsum(w)
        if abs(total - 1) > CHECK_TOL:
            raise ValueError("weights must be nonnegative and sum to one")
        return w if total == 1 else w / total

    def gap(self, weights: ArrayLike) -> float:
        """Observed post-period gap for the supplied simplex weights."""
        w = self._weights(weights)
        if self._exact is None:
            terms = self._gaps * w
            gap = fsum(terms)
            if abs(gap) > ROUNDING * fsum(np.abs(terms)):
                return gap
        # Recover the exact sign when rounding the individual gaps or products
        # can dominate their sum. Normalize the binary weights on the simplex.
        return float(fitted_outcome(self._treated_post, self._donor_post, rational(w))[1])

    def pre_error(self, weights: ArrayLike) -> float:
        """Worst absolute pre-period error for the supplied simplex weights."""
        w = self._weights(weights)
        if self._exact is not None:
            rational_w = rational(w)
            return float(self._exact.pre_error(rational_w) / sum(rational_w))
        # The direct contraction also avoids spurious BLAS floating-point flags.
        residuals = np.einsum("ij,j->i", self._residuals, w)
        return float(np.max(np.abs(residuals)))

    def _minimax(self) -> OptimizeResult | None:
        return _solve(
            np.r_[np.zeros(self.n_donors), 1],
            np.c_[self._constraints, -np.ones(len(self._constraints))],
            np.zeros(len(self._constraints)), np.r_[np.ones(self.n_donors), 0][None, :], self._one,
        )

    def _solver_weights(self, weights: FloatArray) -> FloatArray:
        # HiGHS may represent a zero lower bound with a negative roundoff
        # value. Canonicalize internal results before checking them.
        if np.any(weights < -ROUNDING):
            raise RuntimeError("HiGHS returned a negative donor weight")
        clipped = np.maximum(weights, 0)
        # After donors are excluded the solver works on the remaining columns only.
        return self._weights(clipped, len(clipped))

    def fit(self) -> tuple[float, FloatArray]:
        """Return the smallest worst pre-period error and one attaining weight vector."""
        if self._exact is None:
            try:
                result = self._minimax()
                if result is None:
                    raise RuntimeError("Minimax fitting should always be feasible on the simplex")
                weights = self._solver_weights(result.x[:-1])
                measured = self._fit_optimum(result, weights)
                # Round outward so that the returned cap admits the returned weights exactly.
                shares = rational(weights)
                return max(measured, float_ceiling(self._exact_error(shares) / sum(shares))), weights
            except RuntimeError:
                if self._lp_inputs() is None:
                    raise
        optimum, exact_weights = self._exact_minimax
        weights = np.array(exact_weights, dtype=float)
        tolerance = float_ceiling(optimum)
        self._check_fit(weights, tolerance)
        return tolerance, weights

    @cached_property
    def _exact_minimax(self) -> tuple[Fraction, RationalVector]:
        if self._exact is not None:
            optimum = self._exact.fit()
            if optimum is None:
                raise RuntimeError("Minimax fitting should always be feasible on the simplex")
            return optimum[-1], optimum[:-1]
        # Rational minimax: minimize t subject to rows·w - t <= 0 on the simplex.
        exact = self._rational_inputs()
        zero = Fraction(0)
        solved = solve_lp(
            tuple(row + (Fraction(-1),) for row in exact.rows), (zero,) * len(exact.rows),
            exact.ones + (zero,), (zero,) * exact.n + (Fraction(1),),
        )
        if solved is None:
            raise RuntimeError("Minimax fitting should always be feasible on the simplex")
        return solved[0], solved[1][:-1]

    def _rational_inputs(self) -> ExactWeights:
        if self._rational is None:
            self._rational = self._exact_inputs()
        return self._rational

    def _lp_inputs(self) -> ExactWeights | None:
        """Rational inputs when the simplex tableau stays within the size limit."""
        exact = self._rational_inputs()
        cells = (len(exact.rows) + 1) * (exact.n + len(exact.rows) + 3)
        return exact if cells <= EXACT_LP_CELLS else None

    @cached_property
    def _integer_fit_rows(self) -> tuple[tuple[tuple[int, ...], ...], int]:
        exact = self._rational_inputs()
        rows = exact.rows[:exact.fit_rows]
        # Differences between binary floats have power-of-two denominators.
        scale = max((value.denominator for row in rows for value in row), default=1)
        return tuple(tuple(value.numerator * (scale // value.denominator) for value in row)
                     for row in rows), scale

    def _exact_error(self, weights: RationalVector) -> Fraction:
        """Worst pre-period error of unnormalized rational weights, on their support."""
        rows, row_scale = self._integer_fit_rows
        weight_scale = lcm(*(weight.denominator for weight in weights))
        support = [(j, weight.numerator * (weight_scale // weight.denominator))
                   for j, weight in enumerate(weights) if weight]
        # Both signs of each row are constrained. Use integers to compare the
        # absolute errors, and reduce the fraction once for the largest one.
        largest = max((abs(sum(row[j] * weight for j, weight in support)) for row in rows), default=0)
        return Fraction(largest, row_scale * weight_scale)

    def _anchor(self) -> tuple[FloatArray | None, Fraction | None]:
        """Best-fit weights and their exact worst pre-period error, if available."""
        if self._anchor_cache is None:
            try:
                _, weights = self.fit()
            except RuntimeError:
                self._anchor_cache = None, None
            else:
                shares = rational(weights)
                self._anchor_cache = weights, self._exact_error(shares) / sum(shares)
        return self._anchor_cache

    def _feasible_neighbour(self, weights: FloatArray, tolerance: float) -> FloatArray | None:
        """Mix weights with the best fit until the cap holds in exact arithmetic.

        Solver weights may exceed the cap by rounding. The mixture restores the
        cap exactly, up to the rounding of the mixture itself. Nothing is
        returned when the best fit has no room under the cap.
        """
        shares = rational(weights)
        cap = Fraction(tolerance)
        excess = self._exact_error(shares) / sum(shares) - cap
        if excess <= 0:
            return weights
        anchor, error = self._anchor()
        if anchor is None or error is None or error > cap:
            return None
        share = float(excess / (excess + (cap - error)))
        return (1 - share) * weights + share * anchor

    @staticmethod
    def _agree(first: float, second: float, floor: float = 0) -> bool:
        if not (np.isfinite(first) and np.isfinite(second)):
            return first == second
        return abs(first - second) <= STABILITY_TOL * max(abs(first), abs(second), floor)

    def _confirm(self, weights: FloatArray, tolerance: float, value, floor: float = 0) -> None:
        """Require an exactly feasible neighbour to reproduce a reported value."""
        neighbour = self._feasible_neighbour(weights, tolerance)
        if neighbour is weights:
            return
        if neighbour is None or not self._agree(value(weights), value(neighbour), floor):
            raise _Unstable("The fit cap is within rounding of a point where the answer changes")

    def tolerance_to_zero(self) -> float | None:
        """Smallest absolute fit tolerance admitting zero at radius zero, if any."""
        if self._outside_donor_range():
            return None
        if self._exact is not None:
            exact = self._exact.fit(require_zero=True)
            return None if exact is None else float_ceiling(exact[-1])
        if all(value == self._treated_post for value in self._donor_post):
            return self.fit()[0]
        cap, _ = self._zero_fit()
        return float_ceiling(cap)

    def _zero_fit(self) -> tuple[Fraction, RationalVector]:
        # Represent the zero-gap simplex slice by its vertices before solving.
        # A vertex is a matching donor or a mixture of two bracketing donors.
        # All convex mixtures of those vertices satisfy the original equality.
        exact = self._exact_inputs()
        vertices = exact.zero_gap_weights()
        weights = self._zero_fit_weights(exact, vertices)
        return exact.pre_error(weights), weights

    def _zero_fit_weights(self, exact: ExactWeights, vertices: tuple[RationalVector, ...]) -> RationalVector:
        if len(vertices) == 1:
            return vertices[0]
        residuals = np.array([
            [float(exact_dot(row, vertex)) for vertex in vertices]
            for row in exact.rows[:exact.fit_rows]
        ])
        months, columns = residuals.shape
        model = SyntheticControl(np.zeros(months), residuals, 0, np.zeros(columns))
        _, weights = model.fit()
        shares = rational(weights)
        total = sum(shares)
        return tuple(exact_dot(column, shares) / total for column in zip(*vertices, strict=True))

    def _outside_donor_range(self) -> bool:
        return self._treated_post < min(self._donor_post) or self._treated_post > max(self._donor_post)

    def _fit_optimum(self, result: OptimizeResult, weights: FloatArray) -> float:
        measured = self.pre_error(weights)
        dual = np.minimum(result.ineqlin.marginals, 0)
        # If sum(m) >= -1, the remaining coefficient of the nonnegative
        # error variable is nonnegative and can be dropped for a lower bound.
        normalizer = max(1, -fsum(dual))
        dual /= normalizer
        lower = -np.einsum("i,ij->j", dual, self._constraints)
        magnitude = np.einsum("i,ij->j", np.abs(dual), np.abs(self._constraints))
        bound = float(np.min(lower - ROUNDING * magnitude))
        if measured / self._pre_scale - bound > CHECK_TOL * min(1, 1 / self._pre_scale):
            raise RuntimeError("HiGHS could not certify the minimax fit in the original outcome units")
        # The returned cap covers the returned weights in the original units.
        return measured

    def _exposure(self, values: ArrayLike | None, name: str) -> FloatArray:
        if values is None:
            return np.zeros(self.n_donors)
        exposure = _vector(values, self.n_donors, name)
        if np.any(exposure < 0):
            raise ValueError(f"{name} must be nonnegative")
        return exposure

    def _check_fit(self, weights: FloatArray, tolerance: float) -> float:
        w = self._weights(weights)
        residuals = np.abs(np.einsum("ij,j->i", self._residuals, w))
        error = self.pre_error(w) if self._exact is not None else float(residuals.max())
        # The unit-scale LP tolerance is too large for deciding marginal fits.
        # Allow only summation/representation error, using the weighted row size.
        allowances = ROUNDING * np.einsum("ij,j->i", np.abs(self._residuals), np.abs(w))
        max_allowance = float(allowances.max()) + ROUNDING * abs(tolerance)
        if (not np.isfinite(error) or error - tolerance > max_allowance
                or (self._exact is None and np.any(residuals - tolerance > allowances + ROUNDING * abs(tolerance)))):
            raise RuntimeError("HiGHS weights fail the pre-fit cap in the original outcome units")
        return error

    def _check_zero(self, gap: float, arithmetic_scale: float = 0) -> None:
        if not np.isfinite(gap) or abs(gap) > max(CHECK_TOL * min(1, self._gap_scale), ROUNDING * arithmetic_scale):
            raise RuntimeError("HiGHS weights fail the zero-gap equation in the original outcome units")

    def _weight_system(self, tolerance: float) -> tuple[FloatArray, NDArray[np.intp]]:
        active = np.arange(self.n_donors)
        if tolerance >= self._max_pre_residual:
            return np.empty((0, self.n_donors)), active
        # Subtract the cap using sum(w)=1. This keeps a tiny positive cap, or
        # a tiny violation of a large cap, visible in the constraint matrix.
        with np.errstate(over="ignore"):
            rows = np.vstack((self._residuals, -self._residuals)) - tolerance
        if not np.isfinite(rows).all():
            raise RuntimeError("Original fit inequalities exceed floating-point range")
        while True:
            nonnegative_rows = rows.min(axis=1) >= 0
            excluded = np.any(rows[nonnegative_rows] > 0, axis=0)
            if not excluded.any():
                break
            active = active[~excluded]
            if not len(active):
                raise InfeasibleFitError("No weights meet the requested fit tolerance")
            rows = rows[:, ~excluded]
        rows = rows[rows.max(axis=1) > 0]
        if len(rows):
            rows /= np.array([_scale(row) for row in rows])[:, None]
        return rows, active

    def _extreme(
        self, objective: FloatArray, tolerance: float, system: tuple[FloatArray, NDArray[np.intp]],
        *, certify_zero: bool = False,
    ) -> FloatArray:
        rows, active = system
        costs = objective[active]
        weights = np.zeros(self.n_donors)
        if not len(rows):
            weights[active[np.argmin(costs)]] = 1
            return weights
        # A common offset cannot affect the optimum on the simplex.
        with np.errstate(over="ignore"):
            centered = costs - costs[np.argmin(np.abs(costs))]
        if not np.isfinite(centered).all():
            centered = costs
        scale = _scale(centered)
        cost = centered / scale
        result = _solve(cost, rows, np.zeros(len(rows)), np.ones((1, len(active))), self._one)
        if result is None:
            raise InfeasibleFitError("No weights meet the requested fit tolerance")
        active_weights = self._solver_weights(result.x)
        weights[active] = active_weights
        try:
            self._check_fit(weights, tolerance)
        except RuntimeError:
            # Near the cap, an LP endpoint can miss by more than summation
            # roundoff. Use a feasible neighbour only if it preserves the
            # objective and still passes the dual check below.
            neighbour = self._feasible_neighbour(weights, tolerance)
            if neighbour is None:
                raise
            shares = rational(neighbour)
            if self._exact_error(shares) > Fraction(tolerance) * sum(shares):
                # Rounding the mixture can leave it just outside the cap.
                neighbour, _ = self._anchor()
            if neighbour is None:
                raise
            reduced = neighbour[active]
            if (np.count_nonzero(reduced) != np.count_nonzero(neighbour)
                    or not self._agree(fsum(cost * active_weights), fsum(cost * reduced))):
                raise
            self._check_fit(neighbour, tolerance)
            weights, active_weights = neighbour, reduced
        # For every feasible w, m<=0 and A w<=0 imply m·A w>=0.
        # Thus min_j(c_j-(A^T m)_j) is a lower bound over the simplex.
        dual = np.minimum(result.ineqlin.marginals, 0)
        summands = cost - np.einsum("i,ij->j", dual, rows)
        # Roundoff in the certificate is local to each reduced cost.
        uncertainty = ROUNDING * (np.abs(cost) + np.einsum("i,ij->j", np.abs(dual), np.abs(rows)))
        lower_bound = float(np.min(summands - uncertainty))
        primal = fsum(cost * active_weights)
        allowance = CHECK_TOL * min(1, scale)
        if not np.isfinite(lower_bound) or primal - lower_bound > allowance / scale:
            if not certify_dual(centered, rows, dual, active_weights, summands, allowance):
                raise RuntimeError("HiGHS objective could not be certified by a matching dual bound")
        if certify_zero and np.any(costs < 0) and fsum(costs * active_weights) == 0:
            # A small positive reachable mass could otherwise be hidden by the
            # objective tolerance. Demand an exact bound before claiming zero.
            if not certify_dual(costs, rows, dual, active_weights, summands, 0):
                raise RuntimeError("HiGHS could not certify the absence of admissible exposure")
        return weights

    def gap_range(
        self, tolerance: float | Fraction, radius: float = 0,
        lower_exposure: ArrayLike | None = None, upper_exposure: ArrayLike | None = None,
    ) -> tuple[float, float]:
        """Return the sharp adjusted gap interval under a rectangular spillover set.

        `tolerance` is the absolute pre-fit limit. Each donor's observed outcome
        minus its untreated outcome lies in `[-radius * lower_exposure,
        radius * upper_exposure]`. Missing exposure vectors are zero vectors.
        """
        if isinstance(tolerance, Fraction):
            if tolerance < 0:
                raise ValueError("tolerance must be finite and nonnegative")
        else:
            tolerance = _nonnegative(tolerance, "tolerance")
        radius = _nonnegative(radius, "radius")
        down = self._exposure(lower_exposure, "lower_exposure")
        up = self._exposure(upper_exposure, "upper_exposure")
        if self._exact is not None:
            return self._exact_range(self._exact, tolerance, radius, down, up)
        if isinstance(tolerance, Fraction):
            return self._lp_range(self._rational_inputs(), tolerance, radius, down, up)
        try:
            system = self._weight_system(tolerance)
            with np.errstate(over="ignore"):
                lower_shifts = -radius * down
                upper_shifts = radius * up
            low = self._extreme(self._shifted_costs(lower_shifts, system[1]), tolerance, system)
            high = self._extreme(-self._shifted_costs(upper_shifts, system[1]), tolerance, system)
            endpoints = self._endpoint(low, lower_shifts), self._endpoint(high, upper_shifts)
            for weights, shifts in ((low, lower_shifts), (high, upper_shifts)):
                self._confirm(weights, tolerance, lambda w, s=shifts: self._endpoint(w, s),
                              self._magnitude(weights, shifts))
        except (RuntimeError, ValueError):
            exact = self._bounded_exact()
            if exact is not None:
                return self._exact_range(exact, tolerance, radius, down, up)
            exact = self._lp_inputs()
            if exact is None:
                raise
            return self._lp_range(exact, tolerance, radius, down, up)
        if self._uncertain_sign(endpoints[0], low) or self._uncertain_sign(endpoints[1], high):
            exact = self._bounded_exact()
            if exact is not None:
                return self._exact_range(exact, tolerance, radius, down, up)
            if radius == 0 and not endpoints[0] <= 0 <= endpoints[1]:
                if self._zero_at_cap(tolerance) is not None:
                    return min(endpoints[0], 0), max(endpoints[1], 0)
        return endpoints

    def _magnitude(self, weights: FloatArray, shifts: FloatArray) -> float:
        return fsum(np.abs(self._gaps * weights)) + fsum(np.abs(shifts * weights))

    def _endpoint(self, weights: FloatArray, shifts: FloatArray) -> float:
        """Gap plus weighted donor shifts, evaluated exactly under heavy cancellation."""
        value = fsum((self.gap(weights), fsum(shifts * weights)))
        if abs(value) > CANCELLATION * self._magnitude(weights, shifts):
            return value
        shares = rational(weights)
        corrected = tuple(outcome - Fraction(float(shift)) if share else outcome
                          for outcome, shift, share in zip(self._donor_post, shifts, shares, strict=True))
        return float(fitted_outcome(self._treated_post, corrected, shares)[1])

    def _lp_minimize(
        self, exact: ExactWeights, tolerance: float | Fraction, costs: RationalVector,
    ) -> tuple[Fraction, RationalVector]:
        solved = solve_lp(exact.rows, (Fraction(tolerance),) * len(exact.rows), exact.ones, costs)
        if solved is None:
            raise InfeasibleFitError("No weights meet the requested fit tolerance")
        return solved

    def _lp_range(
        self, exact: ExactWeights, tolerance: float | Fraction, radius: float, down: FloatArray, up: FloatArray,
    ) -> tuple[float, float]:
        r = Fraction(radius)
        low = tuple(g - r * a for g, a in zip(exact.gaps, rational(down), strict=True))
        high = tuple(-g - r * a for g, a in zip(exact.gaps, rational(up), strict=True))
        return (float(self._lp_minimize(exact, tolerance, low)[0]),
                float(-self._lp_minimize(exact, tolerance, high)[0]))

    def _lp_breakdown(
        self, exact: ExactWeights, tolerance: float | Fraction, down: FloatArray, up: FloatArray,
    ) -> Breakdown:
        negative = tuple(-g for g in exact.gaps)
        lo, low_weights = self._lp_minimize(exact, tolerance, exact.gaps)
        hi, high_weights = self._lp_minimize(exact, tolerance, negative)
        hi = -hi
        zero = Fraction(0)
        if lo <= 0 <= hi:
            share = -lo / (hi - lo) if lo != hi else zero
            weights = np.array([(1 - share) * a + share * b
                                for a, b in zip(low_weights, high_weights, strict=True)], dtype=float)
            return self._certify(0, weights, np.zeros(self.n_donors), tolerance, exact=(zero, zero))
        sign = 1 if lo > 0 else -1
        required, opposite = (down, up) if sign > 0 else (up, down)
        exposure = rational(required)
        mass, witness = self._lp_minimize(exact, tolerance, tuple(-a for a in exposure))
        if mass < 0:
            # Each step moves to a vertex with a strictly smaller ratio, so the loop ends.
            signed = exact.gaps if sign > 0 else negative
            while True:
                gap = exact_dot(signed, witness)
                radius = gap / exact_dot(exposure, witness)
                value, candidate = self._lp_minimize(
                    exact, tolerance, tuple(g - radius * a for g, a in zip(signed, exposure, strict=True)))
                if value >= 0:
                    break
                witness = candidate
            shifts = np.array([float(-sign * radius * a) for a in exposure])
            return self._certify(float_ceiling(radius), np.array(witness, dtype=float), shifts, tolerance,
                                 exact=(sign * gap, -sign * gap))
        if self._lp_minimize(exact, tolerance, tuple(-a for a in rational(opposite)))[0] < 0:
            return Breakdown("wrong_direction")
        return Breakdown("no_exposure")

    def _shifted_costs(self, shift: FloatArray, active: NDArray[np.intp]) -> FloatArray:
        # Subtract the common post level before adding spillover. Adding first
        # would round away a small spillover on a large common outcome level.
        origin = self._donor_post[active[np.argmin(np.abs(self._gaps[active]))]]
        costs = np.zeros(self.n_donors)
        try:
            with np.errstate(over="ignore", invalid="ignore"):
                differences = np.array([origin - self._donor_post[i] for i in active], dtype=float)
                costs[active] = differences + shift[active]
        except OverflowError as error:
            raise RuntimeError("Adjusted outcome differences exceed floating-point range") from error
        if not np.isfinite(costs[active]).all():
            raise RuntimeError("Adjusted outcome differences exceed floating-point range")
        return costs

    def _uncertain_sign(self, gap: float, weights: FloatArray) -> bool:
        magnitude = fsum(np.abs(self._gaps * weights))
        return 0 < magnitude and abs(gap) <= ROUNDING * magnitude

    def _zero_at_cap(self, tolerance: float) -> FloatArray | None:
        if self._outside_donor_range():
            return None
        achieved, weights = self._zero_fit()
        if achieved <= Fraction(tolerance):
            return np.array(weights, dtype=float)
        return None

    @staticmethod
    def _exact_range(
        exact: ExactWeights, tolerance: float | Fraction, radius: float, down: FloatArray, up: FloatArray,
    ) -> tuple[float, float]:
        r = Fraction(radius)
        low = tuple(g - r * a for g, a in zip(exact.gaps, rational(down), strict=True))
        high = tuple(g + r * a for g, a in zip(exact.gaps, rational(up), strict=True))
        vertices = exact.weights(tolerance)
        return (float(min(exact_dot(low, w) for w in vertices)),
                float(max(exact_dot(high, w) for w in vertices)))

    def _certify(
        self, radius: float, weights: FloatArray, spillover: FloatArray, tolerance: float | Fraction,
        exact: tuple[Fraction, Fraction] | None = None,
    ) -> Breakdown:
        pre_error = self._check_fit(weights, float(tolerance))
        if exact is None:
            gap = self.gap(weights)
            correction = fsum(spillover * weights)
            adjusted_gap = self._endpoint(weights, spillover)
            arithmetic_scale = fsum(np.abs(self._gaps * weights)) + fsum(np.abs(spillover * weights))
            self._check_zero(adjusted_gap, arithmetic_scale)
        else:
            # The rational witness is known. Its gap and correction are reported
            # directly, since rounding the weights can move a large gap visibly.
            gap, correction = float(exact[0]), float(exact[1])
            adjusted_gap = float(exact[0] + exact[1])
        status = "zero" if radius == 0 else "finite"
        return Breakdown(status, radius, weights, spillover, pre_error, gap, correction, adjusted_gap)

    def _exact_breakdown(
        self, exact: ExactWeights, tolerance: float | Fraction, down: FloatArray, up: FloatArray,
    ) -> Breakdown:
        vertices = exact.weights(tolerance)
        gaps = [exact_dot(exact.gaps, weights) for weights in vertices]
        imin = min(range(len(vertices)), key=gaps.__getitem__)
        imax = max(range(len(vertices)), key=gaps.__getitem__)
        lo, hi = gaps[imin], gaps[imax]
        if lo <= 0 <= hi:
            share = -lo / (hi - lo) if lo != hi else Fraction(0)
            weights = np.array([(1 - share) * a + share * b
                                for a, b in zip(vertices[imin], vertices[imax], strict=True)], dtype=float)
            zero = Fraction(0)
            return self._certify(0, weights, np.zeros(self.n_donors), tolerance, exact=(zero, zero))
        sign = 1 if lo > 0 else -1
        required, opposite = (down, up) if sign > 0 else (up, down)
        exposure = rational(required)
        candidates = [(abs(gap) / mass, gap, weights)
                      for gap, weights in zip(gaps, vertices, strict=True)
                      if (mass := exact_dot(exposure, weights)) > 0]
        if candidates:
            radius, gap, witness = min(candidates, key=lambda item: item[0])
            # The reported budget rounds outward. The shifts use the attaining
            # rational value, since the larger rounded budget also admits it.
            shifts = np.array([float(-sign * radius * a) for a in exposure])
            return self._certify(float_ceiling(radius), np.array(witness, dtype=float), shifts, tolerance,
                                 exact=(gap, -gap))
        opposite_exposure = rational(opposite)
        if any(exact_dot(opposite_exposure, w) > 0 for w in vertices):
            return Breakdown("wrong_direction")
        return Breakdown("no_exposure")

    def breakdown(
        self, tolerance: float | Fraction, lower_exposure: ArrayLike | None = None,
        upper_exposure: ArrayLike | None = None,
    ) -> Breakdown:
        """Return the first radius for which a feasible adjusted gap equals zero.

        An already feasible zero needs no exposure. Beyond that case, positive
        gaps need downward spillover and negative gaps need upward spillover.
        `wrong_direction` means effective exposure exists in the opposite
        direction only. `no_exposure` means no admissible weighted exposure.
        """
        if isinstance(tolerance, Fraction):
            if tolerance < 0:
                raise ValueError("tolerance must be finite and nonnegative")
        else:
            tolerance = _nonnegative(tolerance, "tolerance")
        down = self._exposure(lower_exposure, "lower_exposure")
        up = self._exposure(upper_exposure, "upper_exposure")
        if self._exact is not None:
            return self._exact_breakdown(self._exact, tolerance, down, up)
        if isinstance(tolerance, Fraction):
            return self._lp_breakdown(self._rational_inputs(), tolerance, down, up)
        try:
            return self._float_breakdown(tolerance, down, up)
        except (RuntimeError, ValueError):
            exact = self._bounded_exact()
            if exact is not None:
                return self._exact_breakdown(exact, tolerance, down, up)
            exact = self._lp_inputs()
            if exact is None:
                raise
            return self._lp_breakdown(exact, tolerance, down, up)

    def _float_breakdown(self, tolerance: float, down: FloatArray, up: FloatArray) -> Breakdown:
        system = self._weight_system(tolerance)
        costs = self._shifted_costs(np.zeros(self.n_donors), system[1])
        low_weights = self._extreme(costs, tolerance, system)
        high_weights = self._extreme(-costs, tolerance, system)
        lo = self.gap(low_weights)
        hi = self.gap(high_weights)
        for weights in (low_weights, high_weights):
            self._confirm(weights, tolerance, self.gap, fsum(np.abs(self._gaps * weights)))
        if self._uncertain_sign(lo, low_weights) or self._uncertain_sign(hi, high_weights):
            exact = self._bounded_exact()
            if exact is not None:
                return self._exact_breakdown(exact, tolerance, down, up)
            if not lo <= 0 <= hi:
                weights = self._zero_at_cap(tolerance)
                if weights is not None:
                    return self._certify(0, weights, np.zeros(self.n_donors), tolerance)
        if lo <= 0 <= hi:
            if lo < 0 < hi:
                scale = max(-lo, hi)
                fraction = (-lo / scale) / (hi / scale - lo / scale)
                weights = (1 - fraction) * low_weights + fraction * high_weights
            else:
                weights = low_weights if abs(lo) < abs(hi) else high_weights
            return self._certify(0, weights, np.zeros(self.n_donors), tolerance)

        sign = 1 if lo > 0 else -1
        required, opposite = (down, up) if sign > 0 else (up, down)
        if required.any():
            scale = _scale(required)
            exposure = required / scale
            weights = self._extreme(-exposure, tolerance, system)
            if fsum(exposure * weights) > 0:
                return self._ratio_threshold(tolerance, system, sign, scale, exposure, weights)
            exposed = (required > 0).astype(float)
            if fsum(exposed * self._extreme(-exposed, tolerance, system, certify_zero=True)) > 0:
                raise RuntimeError("HiGHS could not certify the positive exposure magnitude")

        if opposite.any():
            exposed = (opposite > 0).astype(float)
            if fsum(exposed * self._extreme(-exposed, tolerance, system, certify_zero=True)) > 0:
                return Breakdown("wrong_direction")
        return Breakdown("no_exposure")

    def _ratio_threshold(
        self, tolerance: float, system: tuple[FloatArray, NDArray[np.intp]], sign: int,
        exposure_scale: float, exposure: FloatArray, weights: FloatArray,
    ) -> Breakdown:
        """Update the ratio at each vertex with a smaller feasible threshold."""
        previous = inf
        for _ in range(100):
            capacity = fsum(exposure * weights)
            if capacity <= 0:
                raise RuntimeError("The ratio update lost positive exposure")
            scaled_radius = sign * self.gap(weights) / capacity
            radius = scaled_radius / exposure_scale
            with np.errstate(over="ignore"):
                shift = -sign * scaled_radius * exposure
            costs = sign * self._shifted_costs(shift, system[1])
            if not np.isfinite(radius) or radius <= 0 or not np.isfinite(costs).all():
                raise RuntimeError("The positive threshold could not be represented in floating point")
            candidate = self._extreme(costs, tolerance, system)
            margin = sign * fsum((self.gap(candidate), fsum(shift * candidate)))
            uncertainty = ROUNDING * (fsum(np.abs(self._gaps * candidate)) + fsum(np.abs(shift * candidate)))
            if margin >= -uncertainty:
                def ratio(w: FloatArray) -> float:
                    mass = fsum(exposure * w)
                    return sign * self.gap(w) / mass / exposure_scale if mass > 0 else inf
                self._confirm(weights, tolerance, ratio)
                return self._certify(radius, weights, shift, tolerance)
            if radius >= previous:
                break
            previous, weights = radius, candidate
        raise RuntimeError("The original-space radius iteration did not certify an optimum")
