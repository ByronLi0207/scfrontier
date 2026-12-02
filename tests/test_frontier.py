"""Algebraic checks and a three-donor enumeration independent of HiGHS."""
import csv
from itertools import combinations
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
