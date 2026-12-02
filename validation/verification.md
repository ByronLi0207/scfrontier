# Solver and demo verification

## Analytic and independent checks

The two-donor analytic fixture gives a radius of 0.25 and a sharp asymmetric interval of [0, 0.50] at that radius. Its weight-only and fixed-weight spillover-only lower endpoints are 0.10 and 0.075. A separate test finds all five vertices of a three-donor polytope and compares its endpoint and minimum-ratio values to the public solver. An independent linear program with unscaled fit constraints and scalar bisection recovered the Vancouver default radius, `0.955359684788`, at the displayed precision. All 488 scenario states, interval endpoints, and thresholds agree with the preceding release to `1e-8` and the prior stress estimates agree to `1e-12`. [Technical note](../paper/method.md) · [Solver tests](../tests/test_frontier.py)

## Numerical boundary regressions

For at most four donors and three distinct residual rows, the solver enumerates vertices with rational arithmetic using the binary floating-point inputs as supplied. Its sign and feasibility comparisons on these vertices are exact. Larger panels keep the original weights and use the simplex constraint to shift tight fit inequalities and center the objective. Returned fixed-cap weights are checked in original outcome units using a roundoff allowance tied to the weighted row magnitude. Linear objectives have independent dual lower bounds, with rational repair for sparse duals when cancellation would otherwise prevent certification. The ratio iteration starts at a feasible exposed weight and minimizes the signed adjusted gap until the verified optimum is zero to numerical precision. The zero-gap witness is evaluated in the original variables. Results near floating-point resolution are approximate. A failed certificate raises `RuntimeError`.

The regression fixtures cover all of the following.

- A donor exceeding the cap by `1e-10` cannot supply exposure. Its mathematical threshold is infinite.
- Fit caps of `1e-9` and `1e-10` can admit tiny positive weights and yield thresholds of order `1e9` and `1e10`. The lower endpoint is positive at 99% of the threshold. Five-donor fixtures exercise the original-weight LP path as well.
- With the first weight fixed at `0.50000000025`, a small positive gap remains positive. Tiny exposure gives a threshold of about `1000`. Zero exposure gives no finite threshold.
- An unreachable `1e22` coefficient does not erase an attainable endpoint of `-1`. Large common offsets preserve distinct endpoints. Earlier regressions with fixed exposures `1e-10` and `5e-10` retain finite radii `1e10` and `2e9`.

## Reproduction and browser parity

`make all` passed on macOS with Python 3.13.14. It verified the official ZIP and rebuilt 57 months for 21 markets. With `UV_OFFLINE=1`, `make offline` reproduced identical SHA-256 hashes for all 26 frozen or regenerated files checked. Both reported `49 passed`. Separate Python 3.11.15 and 3.12.13 environments passed the same suite. An independently installed wheel passed the five-donor `1e10` radius fixture and the exact cap and endpoint fixtures. [Three-version CI configuration](../.github/workflows/tests.yml)

The [payload tests](../tests/test_demo_data.py) compare the embedded results and recompute each point with the public Python API. Every finite witness is checked against the original panel. The [empirical tests](../tests/test_empirical_calibration.py) also exercise the time splits and counterfactual budget comparison. The [simulation tests](../tests/test_sign_tradeoffs.py) check the three sign categories and paired Monte Carlo summaries.

`make verify-browser` uses local Chrome. The optional screenshot command is `uv run --locked --group browser python scripts/verify_browser.py --screenshots ../review_assets`. With external resources blocked, the article reproduced all 488 selections and displayed a sufficient rounded cap for every positive threshold. Browser regressions cover the January 2013 anchor, slack `0.49`, the shared vertical scale, the common fit cap, the prediction-error cases, and the downloadable technical note. All 8 local article assets and links resolved and the 390 px mobile page had no horizontal overflow. The rendered README loaded its lead figure and 12 local links or assets. The supplied design lint passed all 31 checks on the article and five figures.
