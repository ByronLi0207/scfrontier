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

Treat nondegenerate ranges as continuous uniforms. The two named single-drift scenarios move the donor-weighted untreated outcome against the true effect in these windows. The crossed grid below also tests each drift destination with both signs. The residual and drift remain the same when defining $y^0$ and $y$, which keeps the effect at $\tau$.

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

On the same 400 paired draws, cross effects of −0.50, −0.10, +0.10 and +0.50 log points with assumed Victoria spillover budgets of 0.15, 0.35 and 0.70. Each combination has one no-drift case and 5% and 12% drift cases toward each of Victoria, Toronto and Oshawa, and Edmonton. Crossing each destination with each effect makes drift direction independent of the sign by design. The generated shift remains uniform on [−0.32, −0.10], with zero post-period residual. Drift and effect change the treated outcome by a common additive shift in each replicate, so the grid reuses the donor-side interval endpoints. [All 84 cells and each method](stress_crossed_grid.csv)

For a −0.10 effect and budget 0.35, moving 12% of the weight toward Victoria yields 316 correct declarations, no wrong declarations, and 84 abstentions under the joint method. Moving the same share toward Toronto and Oshawa yields no correct declarations, 399 wrong declarations, and one abstention on the same draws. When the effect is +0.10, the corresponding joint counts are 0 / 264 / 136 toward Victoria and 400 / 0 / 0 toward Toronto and Oshawa. These outcomes quantify the sensitivity to where the post-period weights move. [Crossed counts and Monte Carlo errors](stress_crossed_grid.csv)

The directional slice uses Victoria for positive effects and Toronto and Oshawa for negative effects, keeping the original adverse-drift comparison visible. In that slice, for a −0.10 effect with 5% drift, raising the joint budget from 0.15 to 0.70 replaces 306 wrong signs with abstentions. For a stable +0.50 effect, the same change replaces 248 correct signs with abstentions. The cap changes the spillover box while the weights' fit restriction still applies. [Directional slice data](stress_grid.csv) · [Grid figure](sign_grid.png)

### Comparing sign errors at matched abstention

In each cell let $K$ be the smallest raw call count among the three methods. Within each method, retain the $K$ existing sign declarations whose closest interval endpoint lies farthest from zero. For interval $[L,U]$ the ranking score is $\max(L,-U)$ among signful declarations. Break ties by replicate order. This rule uses the computed intervals alone. If $K=0$, all three methods abstain and the error rate among calls is undefined. Thirteen of the 84 cells have this outcome.

For a −0.10 effect with 12% drift toward Edmonton and a 0.15 budget, the raw call counts are 87, 341, and 36 for weights-only, spillover-only, and joint. At **36 calls and 364 abstentions each**, the joint method and the weights-only method both declare one correct and 35 wrong signs. Spillover-only declares 16 correct and 20 wrong signs. For joint versus spillover-only, wrong signs occur for joint alone in 18 paired trials and for spillover-only alone in three. The difference is **+3.75 percentage points** over all 400 trials, with paired bootstrap standard error **0.74 percentage points**. The error rates among the 36 calls are 97.22% and 55.56%, respectively. Across the 168 pairwise cell comparisons, joint and its comparator agree in total wrong calls in 159, joint has fewer in three, and joint has more in six. [Matched counts, paired differences, and errors](stress_matched_abstention.csv)

The comparison retrospectively equalizes the decision count on these trials. The paired bootstrap resamples the entire trial jointly across methods, recomputes $K$ and the within-method rankings, and estimates the standard deviation of joint-minus-comparator rate differences over 400 bootstrap resamples with seed `20261204`. This quantifies finite-replicate uncertainty conditional on the retained donor histories and the simulated changes. [Simulation code](../scripts/simulate.py)

### Held-out sign risk and call coverage

Each method retains a sign call when its interval excludes zero and its distance from zero reaches a frozen threshold. Call coverage is the share of design-by-draw intervals that yield a sign call. Risk is the fraction of those calls that have the wrong sign. [Geifman and El-Yaniv on selective risk and coverage](https://proceedings.neurips.cc/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html)

For each method and assumed spillover cap, pool the margins across the 28 equally weighted effect-by-drift designs. The calibration batch uses 400 fresh draws of weights, training errors, windows, and spillover, with seed `20261205`. For each target call coverage (10%, 25%, 50%, 75%, and 100%), choose the margin at the corresponding descending rank among existing calls. The rank is the ceiling of the target fraction times all 11,200 intervals. A target at or above the calibration batch's raw call rate keeps every signful interval. Ties at the threshold are accepted. The calibration rule uses interval margins and signful status. True signs enter only the evaluation loss.

Evaluate each frozen rule on the original 400 independent draws with seed `20261203`. At an assumed cap of 0.35 log points and a target of 50%, the methods achieved the following results. Reported uncertainty is one Monte Carlo standard error in percentage points.

| Method | Frozen threshold (log points) | Sign calls / 11,200 | Evaluation call coverage | Wrong signs / calls | Risk among calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Weights only | 0.129 | 5,377 | 48.01% ± 0.78 | 1,289 / 5,377 | 23.97% ± 0.18 |
| Spillover only | 0.373 | 5,596 | 49.96% ± 0.20 | 1,255 / 5,596 | 22.43% ± 0.16 |
| Joint | 0.031 | 5,358 | 47.84% ± 0.84 | 1,261 / 5,358 | 23.53% ± 0.16 |

The joint method had the lowest risk among sign calls at the 10% target and the spillover-only method had the lowest risk at the 50% target for this cap. The achievable coverage differed by method. The joint curve ended at 50.29%, where the threshold retains every joint sign call. This evaluation describes the balanced simulation mixture and retained donor trajectories. Each draw is one independent unit because all designs share that draw's input data. Call coverage uses the standard error of draw-level call fractions, and risk uses the delta method for the ratio of mean wrong-call to call fractions. The reported standard errors condition on the calibration batch. [Risk–coverage figure](risk_coverage.png) · [All thresholds, risks, coverage and Monte Carlo errors](stress_risk_coverage.csv)

### Calibration and evaluation windows separated in time

The table above draws its calibration and evaluation batches from the same 11 overlapping two-month windows and the same three donor histories, with different random seeds. A second pass removes the shared windows: thresholds are frozen on draws from the five earliest windows, the middle window is dropped because it shares a month with each side, and calls are scored on draws from the five latest windows. The training histories remain common to both batches. At an assumed cap of 0.35 log points the results are as follows.

| Method | Target call coverage | Frozen threshold (log points) | Evaluation call coverage | Wrong signs / calls | Risk among calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Weights only | 10% | 1.040 | 7.05% ± 0.16 | 134 / 790 | 16.96% ± 0.90 |
| Spillover only | 10% | 1.088 | 12.12% ± 0.10 | 380 / 1,358 | 27.98% ± 0.46 |
| Joint | 10% | 0.869 | 6.59% ± 0.15 | 96 / 738 | 13.01% ± 0.95 |
| Weights only | 50% | 0.235 | 30.35% ± 0.57 | 899 / 3,399 | 26.45% ± 0.28 |
| Spillover only | 50% | 0.367 | 51.38% ± 0.20 | 1,354 / 5,754 | 23.53% ± 0.15 |
| Joint | 50% | 0.151 | 26.42% ± 0.48 | 752 / 2,959 | 25.41% ± 0.31 |

With the windows separated, the thresholds of the two methods that vary the weights no longer deliver the target call coverage: at the 50% target they call a sign in 26% to 30% of intervals. The ordering of risks at the 10% target is unchanged, with the joint method lowest. At the 50% target the spillover-only method again has the lowest risk and is the only one near its target coverage. The shared-window table therefore overstates how well a frozen threshold transfers to later months for the joint and weights-only methods. [Time-separated results](stress_risk_coverage_disjoint.csv)

Run `make all` from the repository root to reproduce the study from the source archive, or `make offline` with the retained panel. [Simulation code](../scripts/simulate.py)
