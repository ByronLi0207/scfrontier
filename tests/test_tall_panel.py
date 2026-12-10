from fractions import Fraction
from math import cos, sin, tau
from random import Random

import pytest

from scfrontier import SyntheticControl


def test_fit_cap_roundtrips_on_a_tall_hourly_panel() -> None:
    rng = Random(20261210)
    treated = []
    donors = []
    for hour in range(5000):
        load = (540 + 65 * sin(tau * (hour - 6) / 24) + 20 * sin(tau * hour / 168)
                + 35 * cos(tau * hour / (365.25 * 24)) + 0.0006 * hour)
        weather = rng.gauss(0, 6)
        row = [
            round(load + weather + 7 * j + 4 * sin(tau * (hour + 3 * j) / 168)
                  + rng.gauss(0, 4), 2)
            for j in range(8)
        ]
        treated.append(round(0.5 * row[0] + 0.3 * row[1] + 0.2 * row[2]
                             + 2 * sin(tau * hour / 28), 2))
        donors.append(row)
    donor_post = [592.86, 603.95, 612.795, 617.2325, 624.0125, 626.04, 633.6325, 643.8075]
    model = SyntheticControl(treated, donors, 664.9975, donor_post)

    cap, weights = model.fit()
    assert cap == pytest.approx(2.005)
    assert weights == pytest.approx([0.5, 0.3, 0.2, 0, 0, 0, 0, 0])
    assert model.gap_range(cap) == pytest.approx((64.8235, 64.8235))
    result = model.breakdown(cap, lower_exposure=[1, 0, 0, 0, 0, 0, 0, 0])
    assert result.status == "finite"
    assert result.radius == pytest.approx(129.647)
    assert result.pre_error == pytest.approx(cap, rel=0, abs=1e-12)


def test_exact_fit_error_matches_fraction_arithmetic() -> None:
    treated = [2.0**-90, 0.0, -5.0, 2.0, 2.0]
    donors = [
        [2.0**21, 0.0, -2.0**21],
        [2.0**-30, 1.0, -2.0**-20],
        [1.0, 2.0**-50, -6.0],
        [2.0, 2.0, 2.0],
        [2.0, 2.0, 2.0],
    ]
    model = SyntheticControl(treated, donors, 0.0, [0.0] * 3)
    for weights in [(Fraction(1, 2), Fraction(0), Fraction(1, 2)),
                    (Fraction(1, 3), Fraction(1, 7), Fraction(11, 21))]:
        expected = max(
            abs(sum((Fraction(value) - Fraction(target)) * weight
                    for value, weight in zip(row, weights, strict=True)))
            for target, row in zip(treated, donors, strict=True)
        )
        assert model._exact_error(weights) == expected
