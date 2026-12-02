# Solver and demo verification

## Analytic and independent checks

The two-donor analytic fixture gives a radius of 0.25 and a sharp asymmetric interval of [0, 0.50] at that radius. Its weight-only and fixed-weight spillover-only lower endpoints are 0.10 and 0.075. A separate test finds all five vertices of a three-donor polytope and compares its endpoint and minimum-ratio values to the public solver. An independent linear program with unscaled fit constraints and scalar bisection recovered the Vancouver default radius, `0.955359684788`, at the displayed precision. [Technical note](../paper/method.md) · [Solver tests](../tests/test_frontier.py)

## Numerical boundary regressions

The exact path converts raw binary floating-point outcomes to rationals before subtraction. One distinct nonzero residual row allows a direct simplex-edge solution. With up to five donors and three distinct nonzero residual rows, the package can also enumerate vertices as rationals. Larger problems keep the original weights, center donor outcomes before adding spillover, and check the original fit cap and dual bounds. When a solve is ambiguous or a certificate fails, the fallback enumerates rational vertices if there are at most 6,000 candidate active sets. For a gap affected by cancellation, the solver evaluates the raw outcomes on the normalized weights as rationals. Internal roundoff at a weight's zero lower bound is clipped and the fit and objective are rechecked. External weights must be nonnegative. A failed numerical certificate raises `RuntimeError`. [HiGHS numerical options](https://ergo-code.github.io/HiGHS/dev/options/definitions/#small_matrix_value) · [SciPy 1.15.3 HiGHS interface](https://docs.scipy.org/doc/scipy-1.15.3/reference/optimize.linprog-highs.html).

For the smallest fit cap with an exact post-period match, the solver forms the matching donor and bracketing-pair vertices as rationals. It fits a mixture of those vertices and rounds the achieved cap outward. This construction retains the equality when constituent gaps differ by many orders of magnitude. [Derivation](../paper/method.md).

The [regression suite](../tests/test_frontier.py) includes these checks.

- A five-donor integer panel has minimax fit zero and gap interval `[-1.5, 2]` at the returned cap.
- A fit cap of `1e-21` admits a tiny positive weight and a finite radius of about `1e21`. The adjusted lower endpoint is still positive at 99% of that radius. The fixture also runs with fifteen donors.
- Donor outcomes on one strict side of the treated outcome imply no unconstrained zero-gap match, even when gaps differ by more than twenty orders of magnitude.
- At the endpoint of the donor hull, only donors whose post-period outcomes equal the target can be used. A fixture verifies that a very small nonzero gap cannot lower the zero-gap fit cap.
- Equal weights on donors with outcomes `-1e16` and `+1e16` leave the treated outcome of `1` intact. The interval is `[1, 1]`. A larger-panel fixture exercises the floating LP path, and the public weight checks reject the observed negative-weight counterexample.
- Two six-donor panels retain their original thresholds of 2 and about 1.818 and their bounds after a common post-period shift of `1e16`.
- A nearly redundant constraint yields `[-1/3, 1]` at cap 0.5. A different panel with a very small post coefficient needs a 0.5 fit cap for a zero-gap match.
- The original-weight LP distinguishes a strict gap of `1e-15` (threshold about 1,000 with exposure `1e-18`) from two exactly matching donors in a cap-zero mixture with weights 2/3 and 1/3.
- A six-donor minimax cap passes back to the interval method, which returns `[-6/29, 1]` to numerical precision. The public API still rejects a negative caller weight.
- On the archived panel without Victoria, the smallest fit cap allowing a post-period match round trips through both the interval and breakdown APIs. A tighter cap in the regression keeps the gap strictly one-sided.

## Reproduction and browser parity

`make all` rebuilds the panel and results from the official archive. `UV_OFFLINE=1 make offline` rebuilds from the frozen panel. [`uv.lock`](../uv.lock) fixes the dependencies and the [three-version CI configuration](../.github/workflows/tests.yml) targets Python 3.11–3.13. The [payload tests](../tests/test_demo_data.py) recompute the browser states and verify finite witnesses against the original panel. [Empirical tests](../tests/test_empirical_calibration.py) check the policy-window schema, fixed training windows, and the paired spatial protocol. [Simulation tests](../tests/test_sign_tradeoffs.py) check the crossed grid and matched-abstention summaries.

`make verify-browser` uses local Chrome and a temporary HTTP server rooted at `docs/`. The browser checks that local evidence links in the published technical note remain under that root and resolve to the shipped assets. It checks the hosted note's prose against the repository copy after normalizing local link destinations. The browser also checks the numerical lead and its prediction-error condition, the historical and simulation table labels, shared chart scale, sufficient rounded caps, and 390 px layout. The optional screenshot command is `uv run --locked --group browser python scripts/verify_browser.py --screenshots ../review_assets`.
