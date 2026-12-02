# Semi-synthetic sign stress test

The experiment keeps real donor trajectories and generates a treated series whose two-month effect is known. It measures the cost of a change in the untreated comparison relationship or an understated spillover limit when the true effect is near zero. The split between fitting and later evaluation follows the out-of-sample diagnostic rationale discussed by Abadie. [Abadie, Using Synthetic Controls](https://economics.mit.edu/sites/default/files/publications/jel.20191450.pdf#page=7)

## Data and construction

Use the January 2012-centered log indexes of Victoria, Toronto and Oshawa, and Edmonton. The first 42 pre-tax months, January 2012 through June 2015, are training data. Each replicate draws one of the 11 adjacent two-month windows in July 2015–June 2016 with equal probability. Average the selected donor indexes in log-point units to obtain the untreated vector $z^0$. The data come from the retained monthly panel. [Data and attribution](../data/README.md)

For each replicate draw a pre-period weight vector $w_0$ from a Dirichlet distribution with concentration $(33,15,12)$. At each training month generate the treated outcome as $X_t w_0$ plus independent uniform noise on $[-0.05,0.05]$. The test phase has two potential outcomes:

$$
y^0 = (z^0)^\top w_1 + \rho, \qquad y = y^0 + \tau, \qquad z = z^0 + b.
$$

Here $\tau$ is the true treatment effect, $\rho$ is an untreated residual in the two-month mean, and $b$ is the shift on Victoria only. The test weights are $w_1=(1-\lambda)w_0+\lambda e_j$, where $e_j$ puts all mass on the named destination and $\lambda=0$ retains the pre-period weights. The training errors, weights, window choice, residual and spillover are drawn independently within each replicate. Each design uses the same draws of uniform quantiles, windows, training weights and training errors so that comparisons reflect the specified changes. A new seed `20261203` preserves the original synthetic experiment.

| Scenario | True effect | Post-weight change | Untreated residual support | True Victoria shift support |
| --- | ---: | --- | --- | --- |
| Stable positive | +0.10 | None | 0 | [−0.32, −0.10] |
| Stable negative | −0.10 | None | 0 | [−0.32, −0.10] |
| Positive effect with drift | +0.10 | 12% toward Victoria | 0 | [−0.32, −0.10] |
| Negative effect with drift | −0.10 | 12% toward Toronto and Oshawa | 0 | [−0.32, −0.10] |
| Negative effect with residual | −0.10 | None | [+0.10, +0.40] | [−0.32, −0.10] |
| Negative effect with understated cap | −0.10 | None | 0 | [−0.85, −0.45] |
| Negative effect with combined departures | −0.10 | 5% toward Toronto and Oshawa | [−0.10, +0.25] | [−0.70, −0.35] |

Treat nondegenerate ranges as continuous uniforms. The drift scenarios move the donor-weighted untreated outcome against the true effect in these windows. The residual and drift remain the same when defining $y^0$ and $y$, which keeps the effect at $\tau$.

Evaluate the weights-only, fixed-fit spillover-only and joint intervals for each dataset. All test fits use a slack of 0.10 log points above the trial's minimax fit where applicable. Whenever spillover is varied, the assumed Victoria shift is limited to $[-0.35,0]$ log points. The generating weight and shift satisfy these restrictions in the stable scenarios. The other scenarios violate at least one condition. The [machine-readable configuration checks](results.json) record fit admission, shift admission and the presence of an untreated residual separately.

## Directional decisions

An interval entirely on the side of the true effect declares a correct sign. An interval on the opposite side declares a wrong sign. An interval containing zero abstains. A correct sign can coexist with a range that misses the true magnitude. Each method column gives counts in the order **correct / wrong / abstain**, out of 400. The last two columns describe the joint interval, with widths and their Monte Carlo standard errors in log points.

| Scenario | Weights only | Spillover only | Joint | Joint truth inclusion | Joint mean width ± MCSE |
| --- | ---: | ---: | ---: | ---: | ---: |
| Stable positive | 129 / 0 / 271 | 279 / 0 / 121 | 0 / 0 / 400 | 100.00% | 0.9815 ± 0.0246 |
| Stable negative | 0 / 0 / 400 | 134 / 2 / 264 | 0 / 0 / 400 | 100.00% | 0.9815 ± 0.0246 |
| Positive effect with drift | 0 / 264 / 136 | 0 / 399 / 1 | 0 / 264 / 136 | 26.25% | 0.9815 ± 0.0246 |
| Negative effect with drift | 0 / 400 / 0 | 0 / 400 / 0 | 0 / 399 / 1 | 0.00% | 0.9815 ± 0.0246 |
| Negative effect with residual | 0 / 171 / 229 | 1 / 297 / 102 | 0 / 15 / 385 | 80.00% | 0.9815 ± 0.0246 |
| Negative effect with understated cap | 0 / 199 / 201 | 0 / 317 / 83 | 0 / 7 / 393 | 79.75% | 0.9007 ± 0.0238 |
| Negative effect with combined departures | 0 / 383 / 17 | 0 / 400 / 0 | 0 / 353 / 47 | 9.25% | 0.9226 ± 0.0241 |

The joint interval contains both comparators for every replicate. When the joint method declares a sign, each comparator must declare that same sign. Thus jointly varying weights and spillover can trade either kind of declaration for an abstention. Under combined departures, that exchange reduces wrong-sign declarations from 383 or 400 to 353. Under stable positive effects, it reduces correct declarations from 129 or 279 to zero. [Outcome counts, interval properties and Monte Carlo errors](stress_simulation.csv)

### Paired differences

Each difference is the mean of replicate-level indicators for joint minus comparator. Its Monte Carlo standard error is the sample standard deviation of those paired differences divided by $\sqrt{400}$. The estimates below are in percentage points.

| Scenario and comparison | Correct change ± MCSE | Wrong change ± MCSE | Abstain change ± MCSE |
| --- | ---: | ---: | ---: |
| Stable positive, joint vs spillover only | −69.75 ± 2.30 | 0.00 ± 0.00 | +69.75 ± 2.30 |
| Stable negative, joint vs spillover only | −33.50 ± 2.36 | −0.50 ± 0.35 | +34.00 ± 2.37 |
| Combined departures, joint vs weights only | 0.00 ± 0.00 | −7.50 ± 1.32 | +7.50 ± 1.32 |
| Combined departures, joint vs spillover only | 0.00 ± 0.00 | −11.75 ± 1.61 | +11.75 ± 1.61 |

The marginal rate errors in the CSV use $\sqrt{\hat p(1-\hat p)/400}$. Zero observed events give a zero plug-in error. An empirically possible event with zero occurrences still has a one-sided 95% exact binomial upper limit of $1-0.05^{1/400}=0.746\%$. Stable joint wrong-sign calls are structural zeros because the true nonzero effect must lie inside the joint interval. Their upper-limit fields are blank. [All paired comparisons](stress_pairs.csv) · [R statistics documentation for the exact binomial procedure](https://cran.r-project.org/doc/manuals/r-release/packages/stats/refman/stats.html#binom.test)

### Effect, weight drift and spillover budget grid

On the same 400 paired draws, cross effects of −0.50, −0.10, +0.10 and +0.50 log points with drift shares of 0%, 5% and 12% and assumed Victoria budgets of 0.15, 0.35 and 0.70 log points. Drift is toward Victoria for a positive true effect and toward Toronto and Oshawa for a negative one. The generated shift remains uniform on [−0.32, −0.10], with zero post-period residual. Drift and effect change the treated outcome by a common additive shift in each replicate, so the grid reuses the donor-side interval endpoints across them.

For a −0.10 effect with 5% drift, raising the joint budget from 0.15 to 0.70 replaces 306 wrong signs with abstentions. For a stable +0.50 effect, the same change replaces 248 correct signs with abstentions. The 12% drift cells can remain prone to wrong signs even at the largest budget because changing the spillover cap leaves the weights' fit restriction in force. The rates describe outcomes conditional on the historical donor trajectories and the simulated changes. [Full grid for all three methods](stress_grid.csv)

[Joint correct signs, wrong signs and abstentions at the two near-zero effects](sign_grid.png).

Run `make all` from the repository root to reproduce the study from the source archive, or `make offline` with the retained panel. [Simulation code](../scripts/simulate.py)
