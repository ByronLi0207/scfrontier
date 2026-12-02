# Changelog

## Unreleased

- Keep the reduced dimension after donors are excluded by the fit cap, confirm each floating-point endpoint and threshold against an exactly feasible neighbour, fall back to a rational simplex method when they disagree, and evaluate cancelling endpoints exactly.
- Score later backtest gaps over every weight vector within the default fit allowance, and add a risk and coverage check with calibration and evaluation windows separated in time.
- Center donor outcomes before applying spillover, preserve strict gap signs, solve zero-fit constraints over exact donor mixtures, and check marginal fit caps with rational vertices.
- Audit Calgary's influence on cross-market error budgets, compare a fixed-anchor calibration, and evaluate simulation sign rules at independently calibrated thresholds.
- Plot the frontier at three post-window error budgets, clarify the current assumptions in the demo, and ship an icon for static hosting.
- Retain raw outcome differences in the exact solver, handle single-row caps by exact simplex slicing, and reject negative caller weights.
- Separate observed policy gaps from historical forecast errors, compare August with September, and backtest the same protocol across markets.
- Cross drift directions in the stress design, compare methods at matched abstention rates, and publish the technical note with working evidence links.
- Solve small ill-scaled panels with rational vertices and larger thresholds with certified linear programs in the original weights.
- Show sufficient rounded caps beside the counterfactual error assumption and its sensitivity.
- Backtest a fixed-length calibration and report decision, error, and abstention tradeoffs across the semi-synthetic grid.
- Preserve small positive exposures and certify fit caps and zero-gap witnesses in original outcome units.
- Compare scenarios on common plot axes and report exact common fit caps for the fixed normalization.
- Report two-month prediction errors, sensitivity to a separate post-period error budget, and semi-synthetic stress tests with violated assumptions.
- Document the package API and add a test matrix for Python 3.11–3.13.

## 0.1.0 (2026-12-02)

- Implemented sharp gap intervals and minimum signed spillover radii for minimax synthetic controls, with reconstructible zero-gap witnesses.
- Added the Vancouver new-housing-price case study, rolling placebo windows, normalization and donor sensitivity, and fixed-seed bias and containment simulations.
- Added exact and enumerated solver checks, archival data extraction, and an offline interactive article driven by the Python results.
