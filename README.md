# scfrontier: Signed spillover thresholds for synthetic controls

![Required Victoria decline over the pre-tax fit allowance, with three caps on Vancouver prediction error.](docs/frontier.png)

*August–September 2016 mean new-home price gap. The curves show the minimum Victoria decline at each fixed cap on Vancouver counterfactual prediction error.*

<!-- study-summary:start -->
scfrontier computes how much signed donor spillover could erase a synthetic-control gap. For Vancouver’s August–September 2016 new-home prices, the minimum Victoria decline is about **0.96 log points** at **0.10 extra log points** of pre-tax fit error if the corrected comparison exactly predicts no-tax Vancouver prices. At the same fit allowance, the threshold falls to zero with a symmetric prediction error cap of about 0.733 log points. Open `docs/index.html` and move the fit slider to inspect the exact comparison weights and the gap they offset.
<!-- study-summary:end -->

## Quick start

In the repository root, with [uv](https://docs.astral.sh/uv/) and `make` installed:

```sh
make all
make demo
```

The first command downloads the official Statistics Canada archive, extracts the panel, regenerates the analysis and figures, and runs the tests. The second serves the static demo and prints its local address. For a run using the frozen panel and installed dependencies, use `make offline`. For just the interactive report, open `docs/index.html` from the downloaded repository. The assets in `docs/` can also be served by GitHub Pages.

## Method

The fit criterion is maximum absolute pre-tax error. If the best attainable error is `e*`, `W(δ)` contains every nonnegative donor weight vector summing to one with error at most `e* + δ`. For observed post-tax outcomes `y` and `z`, the unadjusted gap at weights `w` is `G(w) = y − zᵀw`.

Let `b` be observed minus untreated donor outcomes and fix nonnegative downward and upward exposures `ℓ` and `u`. At spillover cap `r`, bound each shift by `−rℓⱼ ≤ bⱼ ≤ ruⱼ`. The adjusted gap is `G(w) + bᵀw`. The sharp endpoints are

```text
lower(δ, r) = min over w in W(δ)  G(w) − r ℓᵀw
upper(δ, r) = max over w in W(δ)  G(w) + r uᵀw
```

The endpoints come from linear programs and the interval between them is attainable. At each `δ`, the frontier is the smallest nonnegative `r` whose interval contains zero. If all observed gaps are positive, minimize `G(w)/(ℓᵀw)` over admissible weights with positive downward exposure. If all are negative, minimize `−G(w)/(uᵀw)` over positive upward exposure. When zero is already attainable the threshold is zero. When the needed direction has zero exposure for every admissible weight the threshold is infinite. The [technical note](paper/method.md) gives the sharpness proof, the transformed linear program, and the cases for zero and infinite thresholds.

### Python example

Install the package from the local checkout with `python -m pip install .` in a Python 3.11–3.13 virtual environment. For reproducing the study, use the locked `uv` environment above.

```python
from scfrontier import SyntheticControl

model = SyntheticControl(
    treated_pre=[0.5], donor_pre=[[1.0, 0.0]],
    treated_post=0.7, donor_post=[0.0, 1.0],
)
best_error, _ = model.fit()
solution = model.breakdown(best_error + 0.1, lower_exposure=[1.0, 0.0])
print(solution.radius, solution.weights, solution.adjusted_gap)
```

The example allows only donor 1 to decline. Its exact radius is `0.25`, attained at weights `(0.4, 0.6)`. Run it inside the locked environment with `uv run --locked python`. [Technical example and proof](paper/method.md).

| API | Interpretation |
| --- | --- |
| `fit()` | Smallest absolute pre-fit error `e*` and one attaining weight vector |
| `gap_range(tolerance, radius=0, lower_exposure=None, upper_exposure=None)` | Adjusted gap endpoints. Pass the **absolute** limit `e* + δ` as `tolerance`. A missing exposure vector means all zeros in that direction. |
| `breakdown(tolerance, lower_exposure=None, upper_exposure=None)` | Threshold and an original-unit witness. Status `zero` means no spillover is required. Status `finite` gives a positive radius. Status `wrong_direction` means only the opposite direction has admissible exposure. Status `no_exposure` means neither direction has admissible exposure. The last two statuses have `radius=None` and no witness. |
| `tolerance_to_zero()` | Smallest absolute fit limit admitting zero spillover and zero gap, or `None` if the observed donor simplex cannot attain the treated outcome |

The solver checks fit caps and zero-gap witnesses in original outcome units. Small or one-row problems use rational vertices. Larger problems use linear programs, check primal feasibility and dual bounds, and retry with rational vertices when enumeration is tractable. Solver weights can exceed a fit cap by rounding, so each reported endpoint and threshold is compared with a nearby weight vector that meets the cap in exact arithmetic. If the two disagree by more than one part in a million, the problem is solved again with a rational simplex method, for tableaus of up to 6,000 cells. `fit()` rounds its cap outward so that the returned weights meet it exactly. Post-period objectives are centered before adding spillover. For the smallest zero-spillover fit cap, the solver builds exact zero-gap mixtures of donor pairs before minimizing pre-period error. Negative weights supplied to `gap()` or `pre_error()` raise `ValueError`. A failed numerical certificate raises `RuntimeError`. [Numerical checks](validation/verification.md).

## Data and study design

For each market, transform the index to 100 times the log ratio to its January 2012 level, then average the transformed August and September 2016 values. The index includes the house and land components and retains combined cities as published. The fit ends before the July tax announcement and the outcome window ends before October’s federal mortgage-insurance changes. [Statistics Canada table 18-10-0052-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=1810005201) · [BC tax announcement](https://news.gov.bc.ca/releases/2016PREM0080-001346) · [Federal mortgage-insurance changes](https://www.canada.ca/en/department-finance/news/2016/10/technical-backgrounder-mortgage-insurance-rules-income-proposals-revised-october-14-2016.html).

The additional tax applied at title registration starting August 2, including homes purchased under earlier agreements. The price index tracks contract prices. A reported concentration of late-July registrations makes the distinction relevant to the two-month outcome window. The monthly panel supports separate August and September threshold calculations and cannot align individual contracts with registrations. [Archived registration report](https://archive.news.gov.bc.ca/releases/news_releases_2013-2017/2016FIN0041-001774.htm) · [Statistics Canada index release](https://www150.statcan.gc.ca/n1/daily-quotidien/161013/dq161013b-eng.htm).

Victoria is the only British Columbia donor in the complete panel. It anchors the single-market case. A cooling market can transmit weaker demand or expectations to other markets, while diversion of demand into an untaxed market could raise prices there. Gordon discusses cooling in connected markets, and BCREA reports brief increases in the capital region’s foreign transaction share. Those studies motivate checking both signs and give no estimate for this new-home price spillover. [Gordon](https://doi.org/10.3138/cpp.2019-009) · [BCREA analysis](https://web.bcrea.bc.ca/Connections/articles/2017-07_article3.html).

The demo also refits after excluding Victoria, uses the published base and an alternative start month, and allows broader exposures. The western stress test allows Victoria, Calgary, Edmonton, and Saskatoon to decline. The mixed-sign test allows Victoria to decline and the two Alberta donors to rise.

## Validation

<!-- validation-summary:start -->
| Check | Result |
| --- | --- |
| Best minimax fit | 1.930 log points of pre-tax error and a +1.766-log-point observed gap |
| At +0.10 extra fit error | No-spillover gaps from +0.733 to +2.040 log points |
| Zero-gap witness | 76.72% Victoria and 23.28% Toronto and Oshawa. Observed gap +0.733, correction −0.733, adjusted gap 0.000 log points. Pre-tax error 2.030 log points. |
| Extra fit error that admits zero without spillover | 0.492 log points |
| Last pre-tax year held out | Maximum monthly error 4.597 log points. 10 of 11 overlapping two-month gaps matched or exceeded the observed best-fit gap of +1.766 log points. They ranged from +1.233 to +4.489 log points. |
| Rolling two-month placebos | 10 of 28 best-fit placebo gaps reached the actual best-fit gap. At +0.10, 0 of 28 admitted zero without spillover. Among 21 placebos with finite downward thresholds, 14 reached the actual window’s threshold. |
| Victoria’s two-month pre-tax changes | Median absolute change 0.177 log points. 2 of 52 absolute changes reach the default threshold and 0 of 52 were declines of that size. |
| Alternative index anchors at +0.10 | Victoria thresholds ≈0.281 log points using the published 2007-base index and ≈1.553 log points using January 2013 cumulative changes. |

At +0.10 fit allowance and the exact boundary cap (about 0.96 log points), the lowest gap is +1.241 log points when only spillover varies around the fixed minimax weights, +0.733 when only the weights vary, and 0.000 when both vary. The first two intervals preserve a positive gap and the joint interval permits zero.

At the common absolute pre-tax cap of 2.030 log points, removing Victoria leaves no feasible weights because the best remaining fit error is 2.500. At the default fit allowance, a post-window counterfactual error budget of about 0.733 log points is the threshold for reaching zero without donor spillover. The median absolute rolling two-month gap was 1.215. The rolling gaps are descriptive benchmarks for extrapolation. [Fit and residual comparisons](validation/README.md). The equal-length pre-tax backtest put 0 of 6 subsequent forecast errors within the frozen 0.756-log-point budget. The month-specific thresholds using the same fit allowance were August (≈1.042 log points) and September (≈0.869 log points).

The largest early budget from other markets covered 118 of 120 late windows. Calgary supplied the 5.425-log-point budget for 19 of 20 comparison markets. Excluding its budget leaves 111 of 120 covered. With a fixed January 2012 anchor and a 90th-percentile budget that excludes the target market from early fits, coverage is 107 of 120 in comparison markets and 5 of 6 in Vancouver. These counts score one best-fit weight vector per window. Scored over every weight vector within the default fit allowance, coverage runs from 98 to 109 of 120 in comparison markets and from 3 to 5 of 6 in Vancouver. The resulting 2.214-log-point budget admits either sign for the policy-window gap at the default fit allowance.

The solver is checked against an exact analytic example and independent low-dimensional enumeration. The simulation uses 400 repetitions per scenario and seed `20261202`. At the stipulated budgets, the joint range included the true null in 100.0% of sparse-shift runs (MCSE 0.00 percentage points) and 5.5% of runs with a misspecified exposure set (MCSE 1.14 percentage points). Only the joint range admitted zero in 100.0% of sparse-shift runs. The three methods agreed on whether zero was attainable in 100.0% of runs with a positive effect and no spillover.

The original correctly specified simulations place the true weights and spillover inside the assumed sets by construction. In the semi-synthetic design with a small negative effect, post-period weight drift, counterfactual error and an understated spillover cap, the joint analysis declared the wrong sign in 88.25% of 400 runs and had mean width 0.923 log points. [Semi-synthetic stress study](validation/stress-study.md). With a stable small positive effect, the joint range abstained in 400 of 400 runs. [Sign decisions and abstention across budgets](validation/sign_grid.png). At a true effect of −0.10, 12% drift and a 0.35-log-point cap, the joint analysis made 316 correct calls with drift toward Victoria and 399 wrong calls with drift toward Toronto and Oshawa. [Crossed drift results](validation/stress-study.md).

With a sign cutoff frozen on independent calibration simulations, the joint method called a sign in 47.8% of held-out cases at a 50% target and a 0.35-log-point spillover cap. The sign was wrong in 1,261 of 5,358 calls (23.5%). [Held-out risk–coverage curves](validation/risk_coverage.png).
<!-- validation-summary:end -->

The [machine-readable results](validation/results.json) include the full frontiers, witness weights and shifts, rolling placebo windows, historical Victoria changes, leave-one-out refits, three-way comparisons, and the simulation estimates with Monte Carlo standard errors. The [rolling window figure](validation/placebos.png) places the actual gap alongside pre-tax placebo gaps. The [simulation figure](validation/simulation.png) compares the proportion of runs whose attainable interval contains the true effect across the simulated scenarios.

## Limits of interpretation

A causal reading requires an admissible weighted comparison to recover Vancouver’s untreated outcome after removing the modeled donor shifts. It also requires negligible anticipation during fitting, a fit criterion that transfers to the short post-tax window, and an adequate set of donor exposures. The large held-out error and sensitivity to index anchoring make extrapolation uncertain. The sensitivity intervals are conditional on these assumptions. Sampling uncertainty is outside the model.

Two-month changes in Victoria's index provide an empirical scale. They compare two observed dates, whereas a spillover compares an observed level with its no-tax counterfactual. The overlapping placebo windows are dependent and their proportions are descriptive. The outcome measures new homes over a short window. It supports no conclusion about resale prices, affordability, or later months.

## Related methods

- **SynthBounds** varies near-optimal weights to obtain attainable gaps under a relative fit allowance on squared loss. The zero-spillover slice here is a related weight sensitivity analysis with an additive allowance on worst pre-tax error. [Wheeler’s report and software](https://github.com/apwheele/SynthBounds/blob/main/report.md).
- **Ferguson–Ross** optimize pre-treatment fit subject to an exact post-period match and calibrate misspecification with placebos. That constrained optimization is the closest antecedent for the zero-spillover fit calculation. This project also gives the minimum signed donor shift at a chosen fit cap and uses rolling time windows to describe prediction error. [Ferguson and Ross, §4.1](https://arxiv.org/html/2012.15367v3#S4.SS1).
- **Spillover detection** uses a donor selection procedure and studies bias under selection errors, including how large a donor spillover could change the sign. Here the user specifies exposures before minimizing the signed spillover magnitude jointly over admissible weights. [O’Riordan and Gilligan-Lee](https://arxiv.org/abs/2406.11399).
- **Synthetic control with weight uncertainty** builds an effect range over admissible weights and develops inference for its point closest to zero. The target here is the conditional spillover cap at which the range first includes zero. [Koo and Guo](https://arxiv.org/abs/2511.02632v3).
- **Panels under unknown interference** derives sharp sets with fit-scaled validity bounds and general application-specific interference restrictions, with bootstrap inference. This project uses a signed donor box and reports the smallest cap with an explicit zero-gap witness. [Wei](https://arxiv.org/abs/2608.13466).

## Citation and licenses

Cite the project using [CITATION.cff](CITATION.cff). The code is available under the [MIT license](LICENSE).

Adapted from Statistics Canada, New housing price index (2007=100), table 18-10-0052-01, January 2012 to September 2016. This does not constitute an endorsement by Statistics Canada of this product. [Statistics Canada Open Licence](https://www.statcan.gc.ca/en/terms-conditions/open-licence).
