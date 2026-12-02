"""Minimax synthetic controls and directional spillover sensitivity."""

from dataclasses import dataclass
from fractions import Fraction
from math import fsum, inf
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.optimize import OptimizeResult, linprog

from ._exact import ExactWeights, certify_dual, dot as exact_dot, float_ceiling, rational

FloatArray = NDArray[np.float64]
Status = Literal["zero", "finite", "wrong_direction", "no_exposure"]
FEASIBILITY_TOL = 1e-9
CHECK_TOL = 1e-8
ROUNDING = 128 * np.finfo(float).eps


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
        treated_post: float, donor_post: ArrayLike,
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
        # On the simplex, centering each row by the treated value preserves the gap.
        with np.errstate(over="ignore"):
            self._residuals = pre - treated[:, None]
            self._gaps = observed_treated - observed_donor
        if not np.isfinite(self._residuals).all() or not np.isfinite(self._gaps).all():
            raise ValueError("Outcome differences exceed floating-point range")
        # Keep uniformly scaled problems near one without losing smaller coefficients
        # when columns have widely different magnitudes.
        self._max_pre_residual = float(np.max(np.abs(self._residuals)))
        self._pre_scale = _scale(self._residuals)
        self._gap_scale = _scale(self._gaps)
        residuals = self._residuals / self._pre_scale
        self._constraints = np.vstack((residuals, -residuals))
        self._scaled_gaps = self._gaps / self._gap_scale
        self._ones = np.ones(self.n_donors)
        self._one = np.array([1.0])
        self._treated_post = observed_treated
        self._donor_post = observed_donor.copy()
        self._exact = None
        # A one-row simplex slice admits a cheap exact solution even for wider
        # panels. Small multi-row problems also allow exact vertex enumeration.
        residual_rows = self._residuals[np.any(self._residuals, axis=1)]
        single = not len(residual_rows) or np.all(residual_rows == residual_rows[0])
        if single or (self.n_donors <= 5 and len(np.unique(residual_rows, axis=0)) <= 3):
            exact = ExactWeights(treated, pre, observed_treated, observed_donor)
            if exact.fit_rows <= 1 or (self.n_donors <= 5 and exact.fit_rows <= 3):
                self._exact = exact
        self._zero_face_pre: tuple[FloatArray, FloatArray] | None = None
        if self._exact is None and observed_treated in (observed_donor.min(), observed_donor.max()):
            matches = observed_donor == observed_treated
            if not matches.all():
                self._zero_face_pre = treated.copy(), pre[:, matches].copy()

    def _weights(self, weights: ArrayLike) -> FloatArray:
        w = _vector(weights, self.n_donors, "weights")
        if np.any(w < 0) or np.any(w > 1 + CHECK_TOL):
            raise ValueError("weights must be nonnegative and sum to one")
        total = fsum(w)
        if abs(total - 1) > CHECK_TOL:
            raise ValueError("weights must be nonnegative and sum to one")
        return w if total == 1 else w / total

    def gap(self, weights: ArrayLike) -> float:
        """Observed post-period gap for the supplied simplex weights."""
        w = self._weights(weights)
        if self._exact is not None:
            rational_w = rational(w)
            return float(exact_dot(self._exact.gaps, rational_w) / sum(rational_w))
        terms = self._donor_post * w
        gap = fsum((self._treated_post, *(-terms)))
        magnitude = max(abs(self._treated_post), float(np.max(np.abs(terms))))
        if magnitude > 1e6 and abs(gap) < magnitude * 1e-8:
            rational_w = rational(w)
            return float(Fraction(self._treated_post) - exact_dot(rational(self._donor_post), rational_w) / sum(rational_w))
        return gap

    def pre_error(self, weights: ArrayLike) -> float:
        """Worst absolute pre-period error for the supplied simplex weights."""
        w = self._weights(weights)
        if self._exact is not None:
            rational_w = rational(w)
            return float(max((abs(exact_dot(row, rational_w)) for row in self._exact.rows), default=0) / sum(rational_w))
        # The direct contraction also avoids spurious BLAS floating-point flags.
        residuals = np.einsum("ij,j->i", self._residuals, w)
        return float(np.max(np.abs(residuals)))

    def _minimax(self, *, require_zero: bool) -> OptimizeResult | None:
        equalities = np.r_[self._ones, 0][None, :]
        targets = self._one
        if require_zero:
            equalities = np.vstack((equalities, np.r_[self._scaled_gaps, 0]))
            targets = np.array([1.0, 0.0])
        return _solve(
            np.r_[np.zeros(self.n_donors), 1],
            np.c_[self._constraints, -np.ones(len(self._constraints))],
            np.zeros(len(self._constraints)), equalities, targets,
        )

    def fit(self) -> tuple[float, FloatArray]:
        """Return the smallest worst pre-period error and one attaining weight vector."""
        if self._exact is not None:
            exact = self._exact.fit()
            if exact is None:
                raise RuntimeError("Minimax fitting should always be feasible on the simplex")
            weights = np.array(exact[:-1], dtype=float)
            tolerance = float_ceiling(exact[-1])
            self._check_fit(weights, tolerance)
            return tolerance, weights
        result = self._minimax(require_zero=False)
        if result is None:
            raise RuntimeError("Minimax fitting should always be feasible on the simplex")
        weights = result.x[:-1]
        return self._fit_optimum(result, require_zero=False), weights

    def tolerance_to_zero(self) -> float | None:
        """Smallest absolute fit tolerance admitting zero at radius zero, if any."""
        if self._outside_donor_range(self._donor_post):
            return None
        if self._exact is not None:
            exact = self._exact.fit(require_zero=True)
            return None if exact is None else float_ceiling(exact[-1])
        if self._zero_face_pre is not None:
            # At a hull endpoint, donors strictly inside the hull cannot be
            # used in a zero-gap mixture, however close their outcomes are.
            target, donors = self._zero_face_pre
            model = SyntheticControl(target, donors, 0, np.zeros(donors.shape[1]))
            return model.fit()[0]
        if np.all(self._donor_post == self._treated_post):
            return self.fit()[0]
        result = self._minimax(require_zero=True)
        if result is None:
            return None
        weights = result.x[:-1]
        self._check_zero(self.gap(weights))
        return self._fit_optimum(result, require_zero=True)

    def _outside_donor_range(self, outcomes: FloatArray) -> bool:
        return self._treated_post < float(outcomes.min()) or self._treated_post > float(outcomes.max())

    def _fit_optimum(self, result: OptimizeResult, *, require_zero: bool) -> float:
        measured = self.pre_error(result.x[:-1])
        dual = np.minimum(result.ineqlin.marginals, 0)
        # If sum(m) >= -1, the remaining coefficient of the nonnegative
        # error variable is nonnegative and can be dropped for a lower bound.
        normalizer = max(1, -fsum(dual))
        dual /= normalizer
        lower = -np.einsum("i,ij->j", dual, self._constraints)
        magnitude = np.einsum("i,ij->j", np.abs(dual), np.abs(self._constraints))
        if require_zero:
            equality = result.eqlin.marginals[1] / normalizer * self._scaled_gaps
            lower -= equality
            magnitude += np.abs(equality)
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
                raise ValueError("No weights meet the requested fit tolerance")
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
            raise ValueError("No weights meet the requested fit tolerance")
        weights[active] = result.x
        self._check_fit(weights, tolerance)
        # For every feasible w, m<=0 and A w<=0 imply m·A w>=0.
        # Thus min_j(c_j-(A^T m)_j) is a lower bound over the simplex.
        dual = np.minimum(result.ineqlin.marginals, 0)
        summands = cost - np.einsum("i,ij->j", dual, rows)
        # Roundoff in the certificate is local to each reduced cost.
        uncertainty = ROUNDING * (np.abs(cost) + np.einsum("i,ij->j", np.abs(dual), np.abs(rows)))
        lower_bound = float(np.min(summands - uncertainty))
        primal = fsum(cost * result.x)
        allowance = CHECK_TOL * min(1, scale)
        if not np.isfinite(lower_bound) or primal - lower_bound > allowance / scale:
            if not certify_dual(centered, rows, dual, result.x, summands, allowance):
                raise RuntimeError("HiGHS objective could not be certified by a matching dual bound")
        if certify_zero and np.any(costs < 0) and fsum(costs * result.x) == 0:
            # A small positive reachable mass could otherwise be hidden by the
            # objective tolerance. Demand an exact bound before claiming zero.
            if not certify_dual(costs, rows, dual, result.x, summands, 0):
                raise RuntimeError("HiGHS could not certify the absence of admissible exposure")
        return weights

    def gap_range(
        self, tolerance: float, radius: float = 0,
        lower_exposure: ArrayLike | None = None, upper_exposure: ArrayLike | None = None,
    ) -> tuple[float, float]:
        """Return the sharp adjusted gap interval under a rectangular spillover set.

        `tolerance` is the absolute pre-fit limit. Each donor's observed outcome
        minus its untreated outcome lies in `[-radius * lower_exposure,
        radius * upper_exposure]`. Missing exposure vectors are zero vectors.
        """
        tolerance = _nonnegative(tolerance, "tolerance")
        radius = _nonnegative(radius, "radius")
        down = self._exposure(lower_exposure, "lower_exposure")
        up = self._exposure(upper_exposure, "upper_exposure")
        if self._exact is not None:
            exact_radius = Fraction(radius)
            exact_lo = tuple(g - exact_radius * a for g, a in zip(self._exact.gaps, rational(down), strict=True))
            exact_hi = tuple(g + exact_radius * a for g, a in zip(self._exact.gaps, rational(up), strict=True))
            vertices = self._exact.weights(tolerance)
            return (float(min(exact_dot(exact_lo, w) for w in vertices)),
                    float(max(exact_dot(exact_hi, w) for w in vertices)))
        with np.errstate(over="ignore"):
            low_cost = -self._donor_post - radius * down
            high_cost = -self._donor_post + radius * up
        if not np.isfinite(low_cost).all() or not np.isfinite(high_cost).all():
            raise ValueError("Adjusted outcome differences exceed floating-point range")
        system = self._weight_system(tolerance)
        low = self._extreme(low_cost, tolerance, system)
        high = self._extreme(-high_cost, tolerance, system)
        return self.gap(low) - radius * fsum(down * low), self.gap(high) + radius * fsum(up * high)

    def _certify(
        self, radius: float, weights: FloatArray, spillover: FloatArray, tolerance: float,
    ) -> Breakdown:
        gap = self.gap(weights)
        pre_error = self._check_fit(weights, tolerance)
        correction = fsum(spillover * weights)
        adjusted_gap = gap + correction
        arithmetic_scale = fsum(np.abs(self._gaps * weights)) + fsum(np.abs(spillover * weights))
        self._check_zero(adjusted_gap, arithmetic_scale)
        status = "zero" if radius == 0 else "finite"
        return Breakdown(status, radius, weights, spillover, pre_error, gap, correction, adjusted_gap)

    def _exact_breakdown(self, tolerance: float, down: FloatArray, up: FloatArray) -> Breakdown:
        assert self._exact is not None
        vertices = self._exact.weights(tolerance)
        gaps = [exact_dot(self._exact.gaps, weights) for weights in vertices]
        imin = min(range(len(vertices)), key=gaps.__getitem__)
        imax = max(range(len(vertices)), key=gaps.__getitem__)
        lo, hi = gaps[imin], gaps[imax]
        if lo <= 0 <= hi:
            share = -lo / (hi - lo) if lo != hi else Fraction(0)
            weights = np.array([(1 - share) * a + share * b
                                for a, b in zip(vertices[imin], vertices[imax], strict=True)], dtype=float)
            return self._certify(0, weights, np.zeros(self.n_donors), tolerance)
        sign = 1 if lo > 0 else -1
        required, opposite = (down, up) if sign > 0 else (up, down)
        exposure = rational(required)
        candidates = [(abs(gap) / mass, weights)
                      for gap, weights in zip(gaps, vertices, strict=True)
                      if (mass := exact_dot(exposure, weights)) > 0]
        if candidates:
            radius, witness = min(candidates, key=lambda item: item[0])
            # The reported budget rounds outward. The shifts use the attaining
            # rational value, since the larger rounded budget also admits it.
            shifts = np.array([float(-sign * radius * a) for a in exposure])
            return self._certify(float_ceiling(radius), np.array(witness, dtype=float), shifts, tolerance)
        opposite_exposure = rational(opposite)
        if any(exact_dot(opposite_exposure, w) > 0 for w in vertices):
            return Breakdown("wrong_direction")
        return Breakdown("no_exposure")

    def breakdown(
        self, tolerance: float, lower_exposure: ArrayLike | None = None,
        upper_exposure: ArrayLike | None = None,
    ) -> Breakdown:
        """Return the first radius for which a feasible adjusted gap equals zero.

        An already feasible zero needs no exposure. Beyond that case, positive
        gaps need downward spillover and negative gaps need upward spillover.
        `wrong_direction` means effective exposure exists in the opposite
        direction only. `no_exposure` means no admissible weighted exposure.
        """
        tolerance = _nonnegative(tolerance, "tolerance")
        down = self._exposure(lower_exposure, "lower_exposure")
        up = self._exposure(upper_exposure, "upper_exposure")
        if self._exact is not None:
            return self._exact_breakdown(tolerance, down, up)
        system = self._weight_system(tolerance)
        low_weights = self._extreme(-self._donor_post, tolerance, system)
        high_weights = self._extreme(self._donor_post, tolerance, system)
        lo = self.gap(low_weights)
        hi = self.gap(high_weights)
        # A rounding allowance cannot turn a strictly one-sided donor hull
        # into a match. Cap it in original units for mixed-sign cancellation.
        active_outcomes = self._donor_post[system[1]]
        if float(active_outcomes.min()) < self._treated_post < float(active_outcomes.max()):
            margin = ROUNDING
        else:
            margin = 0
        lo_allowance = margin * min(1, fsum(np.abs(self._gaps * low_weights)))
        hi_allowance = margin * min(1, fsum(np.abs(self._gaps * high_weights)))
        if not self._outside_donor_range(active_outcomes) and lo <= lo_allowance and hi >= -hi_allowance:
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
                costs = sign * (-self._donor_post + shift)
            if not np.isfinite(radius) or radius <= 0 or not np.isfinite(costs).all():
                raise RuntimeError("The positive threshold could not be represented in floating point")
            candidate = self._extreme(costs, tolerance, system)
            margin = sign * fsum((self.gap(candidate), fsum(shift * candidate)))
            uncertainty = ROUNDING * (fsum(np.abs(self._gaps * candidate)) + fsum(np.abs(shift * candidate)))
            if margin >= -uncertainty:
                return self._certify(radius, weights, shift, tolerance)
            if radius >= previous:
                break
            previous, weights = radius, candidate
        raise RuntimeError("The original-space radius iteration did not certify an optimum")
