# Solver and demo verification

## Analytic and independent checks

The two-donor analytic fixture gives a radius of 0.25 and a sharp asymmetric interval of [0, 0.50] at that radius. Its weight-only and fixed-weight spillover-only lower endpoints are 0.10 and 0.075. A separate test finds all five vertices of a three-donor polytope and compares its endpoint and minimum-ratio values to the public solver. An independent linear program with unscaled fit constraints and scalar bisection recovered the Vancouver default radius, `0.955359684788`, at the displayed precision. [Technical note](../paper/method.md) · [Solver tests](../tests/test_frontier.py)

## Numerical boundary regressions

The exact path converts raw binary floating-point outcomes to rationals before subtraction. One distinct nonzero residual row allows a direct simplex-edge solution. With up to five donors and three distinct nonzero residual rows, the package can also enumerate vertices as rationals. Larger panels keep the original weights, center the donor objective, and check dual bounds. The observed endpoint is evaluated using the raw treated outcome and a compensated donor sum. In cases of severe post-period cancellation, the gap is evaluated with rational arithmetic on the supplied inputs. External weights must be nonnegative. A failed certificate raises `RuntimeError`.

The [regression suite](../tests/test_frontier.py) includes these checks.

- A five-donor integer panel has minimax fit zero and gap interval `[-1.5, 2]` at the returned cap.
- A fit cap of `1e-21` admits a tiny positive weight and a finite radius of about `1e21`. The adjusted lower endpoint is still positive at 99% of that radius. The fixture also runs with fifteen donors.
- Donor outcomes on one strict side of the treated outcome imply no unconstrained zero-gap match, even when gaps differ by more than twenty orders of magnitude.
- At the endpoint of the donor hull, only donors whose post-period outcomes equal the target can be used. A fixture verifies that a very small nonzero gap cannot lower the zero-gap fit cap.
- Equal weights on donors with outcomes `-1e16` and `+1e16` leave the treated outcome of `1` intact. The interval is `[1, 1]`. A larger-panel fixture exercises the floating LP path, and the public weight checks reject the observed negative-weight counterexample.
- Earlier regressions cover a donor just above a fit cap, common outcome offsets, and radii of order `1e9` and `1e10` in the original-weight LP. A separate exact fixture retains the strict sign of a small positive gap and computes its exposure threshold of about `1000`.

## Reproduction and browser parity

`make all` rebuilds the panel and results from the official archive. `UV_OFFLINE=1 make offline` rebuilds from the frozen panel. [`uv.lock`](../uv.lock) fixes the dependencies and the [three-version CI configuration](../.github/workflows/tests.yml) targets Python 3.11–3.13. The [payload tests](../tests/test_demo_data.py) recompute the browser states and verify finite witnesses against the original panel. [Empirical tests](../tests/test_empirical_calibration.py) check the policy-window schema, fixed training windows, and the paired spatial protocol. [Simulation tests](../tests/test_sign_tradeoffs.py) check the crossed grid and matched-abstention summaries.

`make verify-browser` uses local Chrome and a temporary HTTP server rooted at `docs/`. The browser checks that local evidence links in the published technical note remain under that root and resolve to the shipped assets. It checks the hosted note's prose against the repository copy after normalizing local link destinations. The browser also checks the numerical lead and its prediction-error condition, the historical and simulation table labels, shared chart scale, sufficient rounded caps, and 390 px layout. The optional screenshot command is `uv run --locked --group browser python scripts/verify_browser.py --screenshots ../review_assets`.
