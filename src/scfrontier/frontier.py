"""Minimax synthetic controls and directional spillover sensitivity."""

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.optimize import OptimizeResult, linprog

FloatArray = NDArray[np.float64]
Status = Literal["zero", "finite", "wrong_direction", "no_exposure"]
FEASIBILITY_TOL = 1e-9
CHECK_TOL = 1e-8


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
        self._simplex = self._ones[None, :]
        self._one = np.array([1.0])

    def _weights(self, weights: ArrayLike) -> FloatArray:
        w = _vector(weights, self.n_donors, "weights")
        if np.any(w < -CHECK_TOL) or abs(w.sum() - 1) > CHECK_TOL:
            raise ValueError("weights must be nonnegative and sum to one")
        return w

    def gap(self, weights: ArrayLike) -> float:
        """Observed post-period gap for the supplied simplex weights."""
        return float(self._gaps @ self._weights(weights))

    def pre_error(self, weights: ArrayLike) -> float:
        """Worst absolute pre-period error for the supplied simplex weights."""
        # The direct contraction also avoids spurious BLAS floating-point flags.
        residuals = np.einsum("ij,j->i", self._residuals, self._weights(weights))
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
        result = self._minimax(require_zero=False)
        if result is None:
            raise RuntimeError("Minimax fitting should always be feasible on the simplex")
        weights = result.x[:-1]
        return self._check_fit(weights, float(result.x[-1]) * self._pre_scale), weights

    def tolerance_to_zero(self) -> float | None:
        """Smallest absolute fit tolerance admitting zero at radius zero, if any."""
        result = self._minimax(require_zero=True)
        if result is None:
            return None
        weights = result.x[:-1]
        self._check_zero(self.gap(weights))
        return self._check_fit(weights, float(result.x[-1]) * self._pre_scale)

    def _exposure(self, values: ArrayLike | None, name: str) -> FloatArray:
        if values is None:
            return np.zeros(self.n_donors)
        exposure = _vector(values, self.n_donors, name)
        if np.any(exposure < 0):
            raise ValueError(f"{name} must be nonnegative")
        return exposure

    def _scaled_limit(self, tolerance: float) -> float:
        # At and above the largest absolute input residual, the limit cannot bind.
        return min(tolerance, self._max_pre_residual) / self._pre_scale

    def _check_fit(self, weights: FloatArray, tolerance: float) -> float:
        error = self.pre_error(weights)
        # Apply a bounded allowance in original units. A large predictor may
        # change the optimization scaling but cannot relax the requested cap.
        if not np.isfinite(error) or error - tolerance > CHECK_TOL * min(1, self._pre_scale):
            raise RuntimeError("HiGHS weights fail the pre-fit cap in the original outcome units")
        return error

    def _check_zero(self, gap: float) -> None:
        if not np.isfinite(gap) or abs(gap) > CHECK_TOL * min(1, self._gap_scale):
            raise RuntimeError("HiGHS weights fail the zero-gap equation in the original outcome units")

    def _extreme(self, objective: FloatArray, tolerance: float) -> FloatArray:
        result = _solve(objective / _scale(objective), self._constraints,
                        np.full(len(self._constraints), self._scaled_limit(tolerance)),
                        self._simplex, self._one)
        if result is None:
            raise ValueError("No weights meet the requested fit tolerance")
        self._check_fit(result.x, tolerance)
        return result.x

    def _has_exposed_weight(self, exposure: FloatArray, tolerance: float) -> bool:
        # On the simplex, positive weighted exposure is equivalent to
        # positive mass on the exposed support, irrespective of magnitudes.
        support = (exposure > 0).astype(float)
        return bool(support.any() and support @ self._extreme(-support, tolerance) > 0)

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
        with np.errstate(over="ignore"):
            low_cost = self._gaps - radius * down
            high_cost = self._gaps + radius * up
        if not np.isfinite(low_cost).all() or not np.isfinite(high_cost).all():
            raise ValueError("Adjusted outcome differences exceed floating-point range")
        return (float(low_cost @ self._extreme(low_cost, tolerance)),
                float(high_cost @ self._extreme(-high_cost, tolerance)))

    def _certify(
        self, radius: float, weights: FloatArray, spillover: FloatArray, tolerance: float,
    ) -> Breakdown:
        gap = self.gap(weights)
        pre_error = self._check_fit(weights, tolerance)
        correction = float(spillover @ weights)
        adjusted_gap = gap + correction
        self._check_zero(adjusted_gap)
        status = "zero" if radius == 0 else "finite"
        return Breakdown(status, radius, weights, spillover, pre_error, gap, correction, adjusted_gap)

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
        low_weights = self._extreme(self._gaps, tolerance)
        high_weights = self._extreme(-self._gaps, tolerance)
        lo = self.gap(low_weights)
        hi = self.gap(high_weights)
        zero_tol = FEASIBILITY_TOL * min(1, self._gap_scale)
        if lo <= zero_tol and hi >= -zero_tol:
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
            # Charnes–Cooper with a coefficient scale that preserves tiny exposures.
            # For v=w/(a'w) and t=1/(a'w), require a'v=1 and sum(v)=t.
            scale = _scale(required)
            exposure = required / scale
            constraints = np.c_[self._constraints, -np.full(len(self._constraints), self._scaled_limit(tolerance))]
            equalities = np.vstack((np.r_[self._ones, -1], np.r_[exposure, 0]))
            result = _solve(np.r_[sign * self._scaled_gaps, 0], constraints,
                            np.zeros(len(constraints)), equalities, np.array([0.0, 1.0]))
            if result is not None:
                if result.x[-1] <= 0:
                    raise RuntimeError("HiGHS returned a nonpositive transformed weight scale")
                weights = result.x[:-1] / result.x[-1]
                # Form the weighted correction at the returned witness in original units.
                capacity = float(exposure @ weights)
                if capacity <= 0:
                    raise RuntimeError("HiGHS returned a threshold witness without positive exposure")
                radius_scaled = sign * self.gap(weights) / capacity
                radius = radius_scaled / scale
                if not np.isfinite(radius) or radius <= 0:
                    raise RuntimeError("The positive threshold could not be represented in floating point")
                return self._certify(radius, weights, -sign * radius_scaled * exposure, tolerance)
            if self._has_exposed_weight(required, tolerance):
                raise RuntimeError("HiGHS could not resolve the threshold despite positive admissible exposure")

        if self._has_exposed_weight(opposite, tolerance):
            return Breakdown("wrong_direction")
        return Breakdown("no_exposure")
