"""Check the browser values and zero-gap solutions against the original panel."""

import csv
import json
from pathlib import Path

import numpy as np
import pytest
from numpy.testing import assert_allclose

from scfrontier import SyntheticControl

ROOT = Path(__file__).resolve().parents[1]
ATOL = 1e-8


@pytest.fixture(scope="module")
def results() -> dict:
    return json.loads((ROOT / "validation/results.json").read_text(encoding="utf-8"))


def contains_display_values(original, displayed) -> bool:
    """Match selected fields and rows in their original order."""
    if isinstance(displayed, dict):
        return isinstance(original, dict) and all(
            key in original and contains_display_values(original[key], value)
            for key, value in displayed.items()
        )
    if isinstance(displayed, list):
        if not isinstance(original, list):
            return False
        rows = iter(original)
        return all(any(contains_display_values(row, value) for row in rows) for value in displayed)
    return original == displayed


def test_study_summary_describes_rounded_weights_and_links_full_precision(
    results: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import render

    study = tmp_path / "STUDY.md"
    study.write_text((ROOT / "STUDY.md").read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(render, "ROOT", tmp_path)
    render.update_readme(results)

    summary = study.read_text(encoding="utf-8").split("<!-- study-summary:end -->", 1)[0]
    assert "rounded comparison weights" in summary
    assert "[Full-precision weights](validation/results.json)" in summary


def test_study_summary_explains_guaranteed_null_containment(
    results: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import render

    published = (ROOT / "STUDY.md").read_text(encoding="utf-8")
    study = tmp_path / "STUDY.md"
    study.write_text(published, encoding="utf-8")
    monkeypatch.setattr(render, "ROOT", tmp_path)
    render.update_readme(results)

    regenerated = study.read_text(encoding="utf-8")
    assert "400 of 400 sparse-shift runs by construction" in regenerated
    assert "the true weights satisfy the pre-treatment fit limit" in regenerated
    assert "the true spillovers stay within the assumed bounds" in regenerated
    assert "MCSE 0.00 percentage points" not in regenerated
    assert "With a misspecified exposure set" in regenerated
    assert regenerated == published


def test_browser_values_match_the_python_analysis(results: dict) -> None:
    source = (ROOT / "docs/study-data.js").read_text(encoding="utf-8")
    prefix = "window.SCFRONTIER_STUDY = "
    assert source.startswith(prefix) and source.endswith(";\n")
    browser = json.loads(source[len(prefix):-2])
    assert browser.keys() == {"meta", "scenarios", "diagnostics", "comparisons"}
    assert browser["meta"] == {key: results["meta"][key] for key in ("default_scenario", "default_slack")}
    assert browser["scenarios"].keys() == results["scenarios"].keys()
    for name, scenario in results["scenarios"].items():
        assert browser["scenarios"][name] == {
            **{key: scenario[key] for key in ("label", "fit_error", "fit_gap", "zero_slack")},
            "frontier": [
                {key: point[key] for key in (
                    "slack", "tolerance", "lower", "upper", "radius", "status",
                    "weights", "spillover", "gap", "correction", "pre_error",
                )}
                for point in scenario["frontier"]
            ],
        }
    for section in ("diagnostics", "comparisons"):
        for key, displayed in browser[section].items():
            assert contains_display_values(results[section][key], displayed), (section, key)


def test_all_displayed_frontiers_match_the_package_and_original_panel(results: dict) -> None:
    with (ROOT / "data/panel.csv").open(encoding="utf-8", newline="") as file:
        header, *rows = csv.reader(file)
    dates = [row[0] for row in rows]
    values = np.array([row[1:] for row in rows], dtype=float)
    cities = header[1:]
    meta = results["meta"]
    treated = cities.index(meta["treated"])
    pre = slice(dates.index(meta["fit_start"]), dates.index(meta["fit_end"]) + 1)
    post = [dates.index(date) for date in meta["post_months"]]
    assert len(values[pre]) == meta["fit_months"]

    for name, scenario in results["scenarios"].items():
        donors = [city for city in cities if city not in (meta["treated"], scenario["omitted_donor"])]
        assert scenario["donor_count"] == len(donors)
        cols = [cities.index(city) for city in donors]
        anchor = scenario["anchor"]
        scale = 1 if anchor == "2007 (published base)" else values[dates.index(anchor)]
        outcomes = 100 * np.log(values / scale)
        x, X = outcomes[pre, treated], outcomes[pre][:, cols]
        y, z = outcomes[post, treated].mean(), outcomes[post][:, cols].mean(axis=0)
        model = SyntheticControl(x, X, y, z)
        fit_error, weights = model.fit()
        assert_allclose([fit_error, model.gap(weights)], [scenario["fit_error"], scenario["fit_gap"]], atol=ATOL)
        zero_tolerance = model.tolerance_to_zero()
        if zero_tolerance is None:
            assert scenario["zero_slack"] is None
        else:
            assert scenario["zero_slack"] == pytest.approx(max(0, zero_tolerance - fit_error), abs=ATOL)
        down = np.array([city in scenario["down"] for city in donors], dtype=float)
        up = np.array([city in scenario["up"] for city in donors], dtype=float)
        previous_radius = np.inf
        for point in scenario["frontier"]:
            where = f"{name}, slack {point['slack']}"
            tolerance = fit_error + point["slack"]
            assert point["tolerance"] == pytest.approx(tolerance, abs=ATOL), where
            assert_allclose(model.gap_range(tolerance), [point["lower"], point["upper"]], atol=ATOL, err_msg=where)
            result = model.breakdown(tolerance, down, up)
            assert result.status == point["status"], where
            radius = point["radius"]
            if radius is None:
                assert result.radius is None and point["weights"] is None, where
                assert np.isinf(previous_radius), where
                continue
            assert radius == pytest.approx(result.radius, abs=ATOL), where
            assert radius <= previous_radius + ATOL, where
            previous_radius = radius
            w = np.array([point["weights"].get(city, 0) for city in donors])
            b = np.array([point["spillover"].get(city, 0) for city in donors])
            assert (w >= -ATOL).all() and abs(w.sum() - 1) <= ATOL, where
            assert (b >= -radius * down - ATOL).all() and (b <= radius * up + ATOL).all(), where
            pre_error = np.max(np.abs(x - (X * w).sum(axis=1)))
            gap = y - np.dot(z, w)
            correction = np.dot(b, w)
            assert pre_error <= tolerance + ATOL and abs(gap + correction) <= ATOL, where
            assert_allclose([pre_error, gap, correction, gap + correction],
                            [point["pre_error"], point["gap"], point["correction"], point["adjusted_gap"]],
                            atol=ATOL, err_msg=where)
            assert_allclose(model.gap_range(tolerance, radius, down, up),
                            [point["lower_at_radius"], point["upper_at_radius"]], atol=ATOL, err_msg=where)
