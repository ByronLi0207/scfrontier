"""Algebraic checks and a three-donor enumeration independent of HiGHS."""
import csv
from fractions import Fraction
from itertools import combinations
from math import inf, nextafter
from pathlib import Path

import numpy as np
import pytest
from numpy.testing import assert_allclose

from scfrontier import SyntheticControl


@pytest.fixture
def toy() -> SyntheticControl:
    return SyntheticControl([0.5], [[1, 0]], 0.7, [0, 1])


def test_asymmetric_bounds_and_witness(toy: SyntheticControl) -> None:
    lower, upper = [1, 0], [0, 2]
    fit_error, fit_weights = toy.fit()
    assert fit_error == pytest.approx(0)
    assert_allclose(fit_weights, [0.5, 0.5])
    assert_allclose(toy.gap_range(0.1, 0.25, lower, upper), [0, 0.5], atol=1e-9)
    result = toy.breakdown(0.1, lower, upper)
    assert result.status == "finite"
    assert_allclose(
        [result.radius, result.pre_error, result.gap, result.correction, result.adjusted_gap],
        [0.25, 0.1, 0.1, -0.1, 0], atol=1e-9,
    )
    assert_allclose(result.weights, [0.4, 0.6])
    assert_allclose(result.spillover, [-0.25, 0])
    assert toy.gap_range(0.1, 0.249, lower, upper)[0] > 0
    assert toy.gap_range(0.1, 0.251, lower, upper)[0] < 0
    assert toy.gap(fit_weights) - 0.25 * (fit_weights @ lower) == pytest.approx(0.075)


def test_negative_gap_requires_upward_spillover() -> None:
    model = SyntheticControl([0.5], [[1, 0]], -0.7, [0, -1])
    result = model.breakdown(0.1, [0, 2], [1, 0])
    assert_allclose(model.gap_range(0.1, 0.25, [0, 2], [1, 0]), [-0.5, 0], atol=1e-9)
    assert result.radius == pytest.approx(0.25)
    assert_allclose(result.spillover, [0.25, 0])
    assert model.breakdown(0.1, [1, 0]).status == "wrong_direction"


def test_zero_is_attained_without_exposure(toy: SyntheticControl) -> None:
    assert toy.tolerance_to_zero() == pytest.approx(0.2)
    for tolerance in (0.2, 0.25):
        zero = toy.breakdown(tolerance)
        assert (zero.status, zero.radius) == ("zero", 0)
        assert_allclose(zero.weights, [0.3, 0.7])
        assert_allclose(zero.spillover, [0, 0])
        assert zero.adjusted_gap == pytest.approx(0, abs=1e-9)


def test_wrong_direction_keeps_positive_lower_endpoint(toy: SyntheticControl) -> None:
    assert toy.gap_range(0.1, 100, upper_exposure=[1, 0])[0] == pytest.approx(0.1)
    result = toy.breakdown(0.1, upper_exposure=[1, 0])
    assert (result.status, result.radius, result.weights) == ("wrong_direction", None, None)


def test_no_admissible_exposed_weight() -> None:
    model = SyntheticControl([0], [[1, 0]], 2, [1, 1])
    result = model.breakdown(0, lower_exposure=[1, 0])
    assert (result.status, result.radius) == ("no_exposure", None)
    assert result.weights is None
    assert model.tolerance_to_zero() is None
    # Positive fit slack permits arbitrarily small exposed mass and a finite radius.
    assert model.breakdown(0.001, lower_exposure=[1, 0]).radius == pytest.approx(1000)


def test_nonuniform_exposure_scale() -> None:
    model = SyntheticControl([1], [[1]], 3, [2])
    result = model.breakdown(0, lower_exposure=[1e-9])
    assert result.radius == pytest.approx(1e9)
    assert_allclose(result.spillover, [-1])


def test_enumeration_of_three_donor_polytope() -> None:
    # w=(u,v,1-u-v), with simplex, .2<=u<=.6, .1<=v<=.5.
    # Enumerate vertices by solving every pair of active constraints directly.
    normals = np.array([[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1]])
    intercepts = np.array([0.6, -0.2, 0.5, -0.1, 1.0])
    points = []
    for i, j in combinations(range(len(normals)), 2):
        intersection = normals[[i, j]]
        if abs(np.linalg.det(intersection)) < 1e-12:
            continue
        uv = np.linalg.solve(intersection, intercepts[[i, j]])
        if np.all(normals @ uv <= intercepts + 1e-12):
            points.append([*uv, 1 - uv.sum()])
    w = np.array(points)
    assert len(w) == 5
    model = SyntheticControl([0.4, 0.3], [[1, 0, 0], [0, 1, 0]], 2.6, [3, 1, 2])
    gap = 2.6 - w @ [3, 1, 2]
    down, up = np.array([1, 0, 2]), np.array([0, 2, 0.5])
    mass = w @ down
    expected = min(gap / mass)
    radius = 0.35
    assert_allclose(model.gap_range(0.2, radius, down, up),
                    [(gap - radius * mass).min(), (gap + radius * (w @ up)).max()])
    result = model.breakdown(0.2, down, up)
    assert result.radius == pytest.approx(expected)
    assert result.adjusted_gap == pytest.approx(0, abs=1e-9)


@pytest.mark.parametrize("method,args", [
    ("gap_range", (0.1, -1)), ("gap_range", (0.1, float("inf"))),
    ("breakdown", (-0.1,)), ("breakdown", (0.1, [-1, 0])),
    ("breakdown", (0.1, [1])), ("breakdown", (0.1, [1, float("nan")])),
    ("gap", ([1.2, -0.2],)), ("pre_error", ([0.3, 0.3],)),
])
def test_invalid_inputs(toy: SyntheticControl, method: str, args: tuple) -> None:
    with pytest.raises(ValueError):
        getattr(toy, method)(*args)


def test_empty_weight_set_is_rejected() -> None:
    model = SyntheticControl([5], [[0, 1]], 0, [0, 0])
    with pytest.raises(ValueError, match="No weights"):
        model.breakdown(1)


def test_mismatched_data_is_rejected() -> None:
    with pytest.raises(ValueError, match="donor_post"):
        SyntheticControl([0], [[0, 1]], 0, [0, 1, 2])


def test_archived_panel_fits_with_floating_point_warnings_enabled() -> None:
    panel = Path(__file__).resolve().parents[1] / "data/panel.csv"
    with panel.open(encoding="utf-8", newline="") as file:
        names, *rows = csv.reader(file)
    values = np.array([row[1:] for row in rows], dtype=float)
    treated = names.index("Vancouver") - 1
    outcomes = 100 * np.log(values / values[0])
    donors = np.delete(outcomes, treated, axis=1)
    model = SyntheticControl(outcomes[:54, treated], donors[:54], outcomes[55:, treated].mean(),
                             donors[55:].mean(axis=0))
    with np.errstate(all="raise"):
        fit_error, weights = model.fit()
    assert fit_error == pytest.approx(1.9299560196)
    assert model.gap(weights) == pytest.approx(1.7663276495)


def test_small_outcome_units_preserve_the_threshold() -> None:
    scale = 1e-12
    model = SyntheticControl([0.5 * scale], [[scale, 0]], 0.7 * scale, [0, scale])
    result = model.breakdown(0.1 * scale, lower_exposure=[1, 0])
    assert result.status == "finite"
    assert result.radius / scale == pytest.approx(0.25)
    assert model.tolerance_to_zero() / scale == pytest.approx(0.2)


@pytest.mark.parametrize("exposure", [1e-10, 5e-10])
@pytest.mark.parametrize("sign", [1, -1])
def test_tiny_exposure_on_the_only_admissible_donor_is_reachable(exposure: float, sign: int) -> None:
    model = SyntheticControl([0], [[1, 0]], sign, [0, 0])
    direction = {"lower_exposure" if sign > 0 else "upper_exposure": [1, exposure]}
    result = model.breakdown(0, **direction)
    assert result.status == "finite"
    assert result.radius == pytest.approx(1 / exposure)
    assert_allclose(result.weights, [0, 1], atol=1e-12)
    assert result.adjusted_gap == pytest.approx(0, abs=1e-12)
    expected = [0, 1] if sign > 0 else [-1, 0]
    assert_allclose(model.gap_range(0, result.radius, **direction), expected, atol=1e-12)
    opposite = {"upper_exposure" if sign > 0 else "lower_exposure": [1, exposure]}
    assert model.breakdown(0, **opposite).status == "wrong_direction"


def test_zero_fit_tolerance_does_not_drop_a_smaller_donor_residual() -> None:
    model = SyntheticControl([0], [[1e10, 1, 0]], 0, [0, 10, -1])
    assert_allclose(model.gap_range(0), [1, 1], atol=1e-12)
    result = model.breakdown(0, lower_exposure=[0, 0, 1])
    assert result.status == "finite"
    assert result.radius == pytest.approx(1.0)
    assert_allclose(result.weights, [0, 0, 1], atol=1e-12)
    assert result.pre_error == pytest.approx(0.0, abs=1e-12)
    assert model.tolerance_to_zero() == pytest.approx(1 / 11)


def test_weights_just_outside_the_absolute_cap_do_not_supply_exposure() -> None:
    model = SyntheticControl([0], [[1, 1.0000000001]], 2, [1, 1])
    result = model.breakdown(1, lower_exposure=[0, 1])
    assert result.status == "no_exposure"
    assert result.radius is None
    assert_allclose(model.gap_range(1, 10, [0, 1]), [1, 1], rtol=0, atol=1e-13)


@pytest.mark.parametrize(("pre_gap", "cap"), [(1, 1e-9), (1, 1e-10), (1e10, 1), (1e8, 0.1)])
def test_tiny_feasible_weight_has_finite_original_space_threshold(pre_gap: float, cap: float) -> None:
    model = SyntheticControl([0], [[pre_gap, 0]], 1, [0, 0])
    result = model.breakdown(cap, lower_exposure=[1, 0])
    expected = pre_gap / cap
    assert result.status == "finite"
    assert result.radius == pytest.approx(expected, rel=1e-12)
    assert result.weights[0] == pytest.approx(cap / pre_gap, rel=1e-12, abs=0)
    assert model.gap_range(cap, expected * 0.99, [1, 0])[0] == pytest.approx(0.01)
    assert model.gap_range(cap, expected, [1, 0])[0] == pytest.approx(0, abs=1e-12)


def test_small_strictly_positive_gap_is_not_zero() -> None:
    first_weight = 0.50000000025
    model = SyntheticControl([first_weight], [[1, 0]], 0, [-1, 1])
    observed = 2 * first_weight - 1
    assert model.breakdown(0).status == "no_exposure"
    result = model.breakdown(0, lower_exposure=[1e-12, 0])
    assert result.status == "finite"
    assert result.radius == pytest.approx(observed / (first_weight * 1e-12), rel=1e-10)
    assert result.gap == pytest.approx(observed, abs=1e-16)
    assert result.adjusted_gap == pytest.approx(0, abs=1e-16)


def test_extrema_distinguish_small_reachable_gaps_with_a_giant_coefficient() -> None:
    constrained = SyntheticControl([0], [[1, 0, 0]], 0, [-1e22, -1, 1])
    assert constrained.gap_range(0) == (-1, 1)
    assert constrained.breakdown(0).status == "zero"
    simplex = SyntheticControl([0], [[0, 0, 0]], 0, [-1, 1, -1e22])
    assert simplex.gap_range(0) == (-1, 1e22)
    assert simplex.breakdown(0, [1, 1, 1]).status == "zero"


@pytest.mark.parametrize(("offset", "difference"), [(1e9, 1), (1e8, 0.1), (1e6, 0.001), (1e4, 1e-5)])
def test_common_outcome_offset_preserves_distinct_endpoints(offset: float, difference: float) -> None:
    model = SyntheticControl([0], [[0, 0]], offset, [0, difference])
    assert model.gap_range(0) == (offset - difference, offset)
    radius = model.breakdown(0, [1, 1]).radius
    true_radius = Fraction(offset) - Fraction(difference)
    assert Fraction(nextafter(radius, -inf)) < true_radius <= Fraction(radius)


@pytest.mark.parametrize(("pre_gap", "cap"), [(1, 1e-9), (1e10, 1)])
def test_original_weight_lp_certifies_a_large_radius(pre_gap: float, cap: float) -> None:
    # Four distinct rows bypass small-polytope enumeration. One sparse active
    # row forces a very small first weight and stresses dual cancellation.
    pre = [[pre_gap / multiplier, 0, 0, 0, 0] for multiplier in (1, 2, 4, 8)]
    model = SyntheticControl([0] * 4, pre, 1, [0, 0, 0, 0, 0])
    exposure = [1, 0, 0, 0, 0]
    result = model.breakdown(cap, exposure)
    expected = pre_gap / cap
    assert result.status == "finite"
    assert result.radius == pytest.approx(expected, rel=1e-12)
    assert result.pre_error == pytest.approx(cap, rel=1e-12, abs=0)
    assert model.gap_range(cap, 0.99 * expected, exposure)[0] == pytest.approx(0.01)
    assert model.gap_range(cap, expected, exposure)[0] == pytest.approx(0, abs=1e-12)


def test_minimax_fit_cap_roundtrips_into_range_for_five_donors() -> None:
    model = SyntheticControl([0], [[1, 0, 2, -1, -2]], 0, [1, -2, 1, 0, 2])
    fit, weights = model.fit()
    assert model.gap_range(fit) == pytest.approx((-1.5, 2))
    assert fit == 0
    assert model.pre_error(weights) == pytest.approx(0, abs=1e-15)


@pytest.mark.parametrize("positive", (1e-9, 1e-10, 1e-12))
@pytest.mark.parametrize("sign", (1, -1))
def test_same_sign_donors_cannot_admit_zero_at_any_fit_tolerance(positive: float, sign: int) -> None:
    donor_post = -sign * np.array([positive, 1e12, 1e12, 1e12, 1e12])
    model = SyntheticControl([0], [[0] * 5], 0, donor_post)
    assert model.tolerance_to_zero() is None
    assert model.breakdown(0).status == "no_exposure"


@pytest.mark.parametrize("donors", (5, 15))
def test_one_fit_row_preserves_attainable_exposure_below_solver_cutoff(donors: int) -> None:
    exposure = [1] + [0] * (donors - 1)
    model = SyntheticControl([0], [exposure], 1, [0] * donors)
    cap = 1e-21
    result = model.breakdown(cap, exposure)
    assert result.status == "finite"
    assert result.radius == pytest.approx(1 / cap, rel=1e-12)
    assert result.weights[0] == pytest.approx(cap, rel=1e-12, abs=0)
    assert model.gap_range(cap, 0.99 / cap, exposure)[0] == pytest.approx(0.01)


def test_raw_treated_level_survives_donor_cancellation() -> None:
    model = SyntheticControl([0], [[1, -1]], 1, [-1e16, 1e16])
    assert model.gap_range(0) == (1, 1)
    assert model.gap([0.5, 0.5]) == 1
    assert model.breakdown(0).status == "no_exposure"
    result = model.breakdown(0, [1, 0])
    assert result.radius == 2
    assert result.adjusted_gap == 0


def test_original_weight_lp_keeps_raw_gap_after_large_cancellation() -> None:
    model = SyntheticControl([0] * 4, [[1, -1, 0, 0, 0, 0], [0, 0, 1, 0, 0, 0],
                                      [0, 0, 0, 1, 1, 0], [0, 0, 0, 0, 0, 1]],
                             1, [-1e16, 1e16, 5, 5, 5, 5])
    assert model.gap_range(0) == (1, 1)
    assert model.breakdown(0).status == "no_exposure"
    result = model.breakdown(0, [1, 0, 0, 0, 0, 0])
    assert result.radius == 2
    assert result.adjusted_gap == 0


@pytest.mark.parametrize("method", ("gap", "pre_error"))
def test_negative_caller_weights_are_rejected_even_if_they_sum_to_one(method: str) -> None:
    model = SyntheticControl([0], [[0, 0]], 0, [1e10, 0])
    with pytest.raises(ValueError, match="nonnegative"):
        getattr(model, method)([-1e-9, 1.000000001])


def test_zero_at_a_donor_hull_boundary_uses_only_matching_donors() -> None:
    donor_pre = [[1, 0, 1, 0, 0, 0], [1, 0, 0, 1, 0, 0],
                 [1, 0, 0, 0, 1, 0], [1, 0, 0, 0, 0, 1]]
    model = SyntheticControl([0] * 4, donor_pre, 0, [0, -1e-12, -1e12, -1e12, -1e12, -1e12])
    # The second donor fits better but is strictly below the target outcome.
    assert model.tolerance_to_zero() == 1
    assert model.breakdown(0).status == "no_exposure"
    assert model.breakdown(1).status == "zero"


@pytest.mark.parametrize("scale", [1.0, -1.0])
def test_tiny_strict_gap_survives_exact_fit_constraints(scale: float) -> None:
    model = SyntheticControl(
        [0] * 4, [[k, -k] for k in range(1, 5)], scale * 2**-48, [1, -1],
    )
    gap = scale * 2**-48
    assert model.gap_range(0) == (gap, gap)
    assert model.breakdown(0).status == "no_exposure"
    exposure = [2**-49] * 2
    result = model.breakdown(0, exposure if scale > 0 else None, exposure if scale < 0 else None)
    assert result.status == "finite"
    assert result.radius == 2


def test_nearly_redundant_weak_fit_constraint() -> None:
    model = SyntheticControl(
        [0] * 4,
        [[1, .2499999999, 0], [1, .25, 0], [.25, 0, .125], [.125, .375, 0]],
        1, [2, 1, 0],
    )
    assert model.gap_range(.5) == pytest.approx((-1/3, 1))
    assert model.breakdown(.5).status == "zero"


@pytest.mark.parametrize(("treated", "donors", "exposure", "expected_range", "expected_radius"), [
    (2, [-2, 0, -4, -4, -4, -4], [1.6, 1, 0, 0, 0, 0], (0, 6), 2),
    (4, [0, 2, 0, 0, 0, 0], [2, 1.1, 0, 0, 0, 0], (-.2, 4), 2 / 1.1),
])
def test_common_post_translation_preserves_bounds_and_breakdown(
    treated: float, donors: list[float], exposure: list[float],
    expected_range: tuple[float, float], expected_radius: float,
) -> None:
    pre = [[1, 0, 0, 0, 0, 0], [0, 1, 0, 0, 0, 0]]
    for offset in (0, 10**16):
        model = SyntheticControl([0, 0], pre, offset + treated, [offset + value for value in donors])
        assert model.gap_range(1, 2, exposure) == pytest.approx(expected_range, abs=1e-15)
        result = model.breakdown(1, exposure)
        assert result.radius == pytest.approx(expected_radius)
        assert result.adjusted_gap == pytest.approx(0, abs=1e-15)


def test_zero_fit_cap_does_not_drop_small_post_coefficients() -> None:
    model = SyntheticControl(
        [0, 0], [[0, 1, 0, 0, 0, 0], [0, 0, 1, 1, 1, 1]],
        0, [-1e-9, 1e-9] + [-1e12] * 4,
    )
    assert model.gap_range(0) == (1e-9, 1e-9)
    cap = model.tolerance_to_zero()
    assert cap == .5
    assert model.breakdown(cap).status == "zero"


def test_tiny_strict_gap_between_unit_post_outcomes_needs_spillover() -> None:
    model = SyntheticControl(
        [0, 0], [[1, -1, 0, 0, 0, 0], [0, 0, 1, 1, 1, 1]],
        1e-15, [-1, 1, 0, 0, 0, 0],
    )
    assert model.gap_range(0) == (1e-15, 1e-15)
    assert model.breakdown(0).status == "no_exposure"
    result = model.breakdown(0, [1e-18, 1e-18, 0, 0, 0, 0])
    assert result.status == "finite"
    assert result.radius == pytest.approx(1000)


def test_exact_matching_donors_do_not_create_rounded_gap() -> None:
    model = SyntheticControl(
        [0, 0], [[1, -2, 0, 0, 0, 0], [0, 0, 1, 1, 1, 1]],
        1, [1, 1, 0, 0, 0, 0],
    )
    cap = model.tolerance_to_zero()
    assert cap == 0
    assert model.gap_range(cap) == (0, 0)
    assert model.breakdown(cap).status == "zero"
    assert model.breakdown(cap, [1e-18] * 6).radius == 0


def test_returned_minimax_cap_roundtrips_with_internal_roundoff() -> None:
    model = SyntheticControl(
        [2, 0, -1, -2],
        [[2, 1, -3, 3, -1, 0], [-3, -1, 1, 3, -3, -3],
         [0, 2, 2, -3, -2, -2], [-3, 2, 1, 3, 0, -3]],
        0, [-3, 1, 3, 3, 2, -1],
    )
    cap, weights = model.fit()
    assert cap == pytest.approx(1)
    assert np.all(weights >= 0)
    # Exact extrema at cap 1 are attained at distinct feasible vertices.
    assert model.gap_range(cap) == pytest.approx((-6/29, 1))
    with pytest.raises(ValueError, match="weights must be nonnegative"):
        model.gap([1, -1e-16, 0, 0, 0, 0])


def test_zero_fit_cap_roundtrips_on_panel_without_victoria() -> None:
    panel = Path(__file__).resolve().parents[1] / "data/panel.csv"
    with panel.open(encoding="utf-8", newline="") as file:
        names, *rows = csv.reader(file)
    values = np.array([row[1:] for row in rows], dtype=float)
    treated, excluded = (names.index(name) - 1 for name in ("Vancouver", "Victoria"))
    outcomes = 100 * np.log(values / values[0])
    donors = np.delete(outcomes, (treated, excluded), axis=1)
    model = SyntheticControl(outcomes[:54, treated], donors[:54], outcomes[55:, treated].mean(),
                             donors[55:].mean(axis=0))
    cap = model.tolerance_to_zero()
    assert cap == pytest.approx(3.9195565080)
    assert model.gap_range(cap)[0] <= 0 <= model.gap_range(cap)[1]
    assert model.breakdown(cap).status == "zero"
    assert model.breakdown(cap - 1e-6).status == "no_exposure"


# Counterexamples from the fifth review round: inputs where floating point alone
# gave a wrong dimension, a finite threshold that does not exist, or a lost unit.

def test_excluded_donor_columns_keep_the_reduced_dimension():
    spare = 11
    model = SyntheticControl(
        [0, 0], [[2, -3] + [0] * spare, [0, 0] + [1] * spare], 2, [0, 1] + [0] * spare)
    assert model.gap_range(0) == pytest.approx((1.6, 1.6))
    result = model.breakdown(0, [1, 1] + [0] * spare)
    assert result.status == "finite"
    assert result.radius == pytest.approx(1.6)
    assert result.weights[:2] == pytest.approx([0.6, 0.4])


def test_cap_at_the_best_fit_does_not_admit_a_donor_by_rounding():
    donors = 20
    exposure = [1] + [0] * (donors - 1)
    model = SyntheticControl(
        [0, 0], [[2, 2] + [0] * (donors - 2), [2.0 ** -48, 0] + [2] * (donors - 2)], 1, [0] * donors)
    error, weights = model.fit()
    assert error == 1
    assert weights[0] == 0
    # Only weights with no mass on the first donor meet the cap of one exactly.
    assert model.gap_range(1, 2, exposure) == (1, 1)
    assert model.breakdown(1, exposure).status == "no_exposure"


def test_donor_above_the_cap_by_less_than_one_ulp_is_excluded():
    model = SyntheticControl(
        [-1, 0], [[1, 1 + 2.0 ** -52, 9, 9, 9, 9, 9], [0.5, -0.5, 0, 0, 0, 0, 0]], 1,
        [0, 2, 9, 9, 9, 9, 9])
    # The first donor misses the treated unit by exactly two in the first month.
    # The second misses by 2 + 2**-52, which the subtraction rounds to two, so
    # floating point alone admits it under a cap of two.
    assert model.gap_range(2) == (1, 1)
    result = model.breakdown(2, [1] * 7)
    assert (result.status, result.radius) == ("finite", 1)
    assert result.weights[1] == 0


def test_adjusted_gap_keeps_a_unit_next_to_large_outcomes():
    model = SyntheticControl([0, 0], [[1] * 20, [2] * 20], 1, [-1e16] * 20)
    result = model.breakdown(2, [1] * 20)
    assert result.status == "finite"
    # The exact threshold is 1e16 + 1, which rounds to the reported radius.
    assert result.radius == 1e16
    assert model.gap_range(2, result.radius, [1] * 20)[0] == 1
    assert result.adjusted_gap == 1


def test_exact_witness_fields_do_not_depend_on_rounded_weights():
    model = SyntheticControl([0], [[2, -3]], 0.1, [-2e16, 3e16])
    result = model.breakdown(0, [1, 1])
    assert (result.gap, result.correction, result.adjusted_gap) == (0.1, -0.1, 0)


def test_rational_simplex_matches_vertex_enumeration():
    from fractions import Fraction

    from scfrontier._exact import ExactWeights

    rng = np.random.default_rng(20261202)
    for _ in range(60):
        donors, months = int(rng.integers(2, 6)), int(rng.integers(1, 4))
        pre = rng.integers(-4, 5, (months, donors)).astype(float)
        treated = rng.integers(-2, 3, months).astype(float)
        post = rng.integers(-3, 4, donors).astype(float)
        model = SyntheticControl(treated, pre, float(rng.integers(-3, 4)), post)
        exact = ExactWeights(treated, pre, model._treated_post, post)
        down = rng.integers(0, 3, donors).astype(float)
        up = rng.integers(0, 3, donors).astype(float)
        tolerance = float(Fraction(int(rng.integers(0, 9)), 2))
        try:
            expected = model._exact_range(exact, tolerance, 0.5, down, up)
        except ValueError:
            with pytest.raises(ValueError):
                model._lp_range(exact, tolerance, 0.5, down, up)
            continue
        assert model._lp_range(exact, tolerance, 0.5, down, up) == expected
        by_vertices = model._exact_breakdown(exact, tolerance, down, up)
        by_simplex = model._lp_breakdown(exact, tolerance, down, up)
        assert (by_simplex.status, by_simplex.radius) == (by_vertices.status, by_vertices.radius)
