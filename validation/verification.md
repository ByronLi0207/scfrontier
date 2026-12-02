# Solver and demo verification

## Analytic and independent checks

The two-donor analytic fixture in the [technical note](../paper/method.md) gives a radius of 0.25 and a sharp asymmetric interval of [0, 0.50] at that radius. The weight-only and fixed-weight spillover-only lower endpoints are 0.10 and 0.075. The [solver tests](../tests/test_frontier.py) reproduce those values, reflect the signs for a negative-gap case, and check zero exposure, a wrong direction, zero already attainable, nonuniform exposure, rescaling, and infeasible fits. A separate test intersects every pair of linear constraints in a three-donor simplex to enumerate the five feasible vertices. It compares the interval endpoints and the minimum ratio over those vertices with the solver.

The solver normalizes the linear-program coefficients before optimization and uses a numerical feasibility tolerance of `1e-9` in those coordinates. A witness is checked in the original variables. Results close to machine-scale feasibility thresholds depend on numerical tolerance. The asserted residual tolerance for the housing data is `1e-8` log points.

## Reproduction and browser parity

`make all` passed with Python 3.13.14 and the locked numerical dependencies. It verified the official ZIP and extracted 57 monthly observations for 21 markets. `make offline` run with `UV_OFFLINE=1` reproduced identical SHA-256 hashes for 15 generated or frozen files, including the browser payload, CSV tables, README, and four figures. Each command reported `21 passed`. A separately installed wheel returned `0.25` and an adjusted gap of `0.00` for the README example.

The [payload tests](../tests/test_demo_data.py) compare the embedded result with `results.json`, recompute each scenario using the public Python API, and check every finite witness in the original panel. Calculations cover 8 scenarios and 61 fit allowances per scenario. The audits check simplex weights, fit error, spillover signs and caps, the original gap, weighted correction, adjusted gap, and the interval at the computed radius.

`make verify-browser` uses local Chrome. The optional screenshot command is `uv run --locked --group browser python scripts/verify_browser.py --screenshots ../review_assets`. With external resources blocked, the standalone article reproduced the threshold or no-solution state and the displayed witness for all 488 selections. Its 7 local links and assets resolved. Chrome exercised keyboard navigation and checked the 390 px layout for horizontal overflow. The rendered README loaded its main figure and resolved all 8 local links and assets. The supplied design lint passed all 27 checks on the article, lead figure, cover, and two validation figures.
