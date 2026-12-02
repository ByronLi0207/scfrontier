# Empirical and simulation validation

Run `make all` from the repository root to download and verify the official archive and rebuild the results. Run `make offline` to use the frozen panel. The exact fixture and independent polytope enumeration are described in the [technical note](../paper/method.md). The pinned environment and all analysis code are included in the repository.

| File | Contents |
|---|---|
| [`results.json`](results.json) | Full precision results, definitions, diagnostics, simulation design and frontiers |
| [`scenarios.csv`](scenarios.csv) | Alternative exposure and index treatments at 0.10 log points of extra fitting error |
| [`frontier.csv`](frontier.csv) and [`weights.csv`](weights.csv) | Fit allowance, sharp intervals, thresholds and numeric witnesses for each plotted case |
| [`placebos.csv`](placebos.csv) | Two-month placebo outcomes from expanding training windows |
| [`fit_slack_calibration.csv`](fit_slack_calibration.csv) | Rolling zero-bracketing, interval widths and residual budgets at four fit allowances |
| [`holdout_two_month.csv`](holdout_two_month.csv) | Overlapping two-month forecasts from one fixed early fit |
| [`blocked_calibration.csv`](blocked_calibration.csv) | Equal-length pre-tax forecasts, early anchor selection, and later budget evaluation |
| [`policy_window.csv`](policy_window.csv) | Observed policy-window gap under the equal-length design |
| [`monthly_policy_window.csv`](monthly_policy_window.csv) | August and September thresholds at the common pre-tax fit cap |
| [`spatial_calibration.csv`](spatial_calibration.csv) | Selected-anchor folds for each focal market in the same pre-tax protocol |
| [`spatial_calibration_markets.csv`](spatial_calibration_markets.csv) | Early budget sources and late-window counts by focal market |
| [`spatial_fixed_anchor.csv`](spatial_fixed_anchor.csv) | Later common-anchor forecasts and other-market percentile budgets |
| [`spatial_fixed_anchor_references.csv`](spatial_fixed_anchor_references.csv) | Reference-market early maxima with the target market omitted from every fit |
| [`counterfactual_error.csv`](counterfactual_error.csv) | Spillover thresholds and gap arithmetic under bounded post-window prediction error |
| [`counterfactual_error_frontier.csv`](counterfactual_error_frontier.csv) | Three fixed prediction-error budgets evaluated across the full fit-slack grid |
| [`common_fit_cap.csv`](common_fit_cap.csv) | Same-anchor scenario comparison at the baseline absolute cap |
| [`weight_quantifiers.csv`](weight_quantifiers.csv) | Effect sets for at least one weight or for every weight under fixed common donor shifts |
| [`victoria_volatility.csv`](victoria_volatility.csv) | Signed and absolute two-month changes in Victoria’s new-home price index before the tax |
| [`leave_one_out.csv`](leave_one_out.csv) | Donor omissions evaluated at both a refitted and a common fitting limit |
| [`simulation.csv`](simulation.csv) | Effect-set inclusion, false sign declarations and Monte Carlo error by method and scenario |
| [`stress_simulation.csv`](stress_simulation.csv) | Effect-set inclusion, sign decisions and interval widths under post-window drift and underbudgeting |
| [`stress_pairs.csv`](stress_pairs.csv) | Paired Monte Carlo contrasts in decision rates |
| [`stress_grid.csv`](stress_grid.csv) | Decision rates across effect sizes, drift and spillover budgets |
| [`stress_crossed_grid.csv`](stress_crossed_grid.csv) | Decision rates with both directions of weight drift crossed with both effect signs |
| [`stress_matched_abstention.csv`](stress_matched_abstention.csv) | Sign decisions at the same empirical number of calls within each simulation cell |

## Vancouver witness and restricted comparisons

The smallest worst pre-tax error is **1.929956** log points. The minimax weights give a **+1.766328** log-point observed gap in August–September 2016. At an extra fit allowance of 0.10, the sharp no-spillover interval is **[+0.732961, +2.040120]**. Fixing the minimax weights and permitting a Victoria decline of up to 0.955360 leaves the lower endpoint at **+1.241020**. Jointly varying weights and permitting that decline makes the lower endpoint zero. Holding the minimax weights fixed would require a Victoria decline of **3.212361** log points to erase the gap.

The threshold witness assigns **76.720929%** to Victoria and **23.279071%** to Toronto and Oshawa. Its worst pre-tax error is **2.029956** log points. Its observed gap is **+0.732961** and the weighted spillover correction is **−0.732961**, giving an adjusted gap of zero to numerical precision. Every exported witness is checked against its spillover box, the fit constraint and the zero-gap equation. For positive thresholds the analysis also evaluates the interval at the computed radius and just below it. The no-spillover fit allowance for zero is **0.491667** log points, measured above the optimum.

Victoria is the only other British Columbia market with full coverage in the archival panel. Buyer substitution could put upward pressure on Victoria’s prices. The default downward stress scenario is also worth distinguishing because Gordon documents co-movement in Victoria and Vancouver’s resale markets during the regional slowdown. The time span and resale outcomes in that study differ from this two-month new-home exercise. [Gordon, Figure 13](https://doi.org/10.3138/cpp.2019-009)

At allowance 0.10, Victoria rising admits no finite erasure threshold. The symmetric Victoria scenario gives the same threshold as Victoria falling. The western stress scenario allows Victoria, Calgary, Edmonton and Saskatoon to fall, each by up to the chosen radius. The mixed scenario allows Victoria to fall and Calgary and Edmonton to rise. Both yield 0.955360 at the default allowance. An attaining set of weights in both scenarios is the Victoria/Toronto and Oshawa pair. These wider sets are stress scenarios based on geography. Omitting Victoria altogether worsens the best fit to **2.500398**, rendering the original absolute fit limit infeasible. With the donor pool refitted, zero needs **1.419158** log points of fit slack alone. Without Toronto and Oshawa, the original absolute fit limit is also infeasible, and the radius at the refitted limit plus 0.10 is **2.158888**. The full leave-one-out table shows which comparisons change when the fit cap changes with the donor pool.

The common-cap table uses **2.029956** log points as the absolute pre-tax maximum for every January 2012 scenario. Its `infeasible_fit` status means the donor pool has no weights at that cap. Its `wrong_direction` status means the fit is feasible and the modeled spillover only moves the gap farther from zero. Refitting without Victoria and then adding 0.10 raises the cap to **2.600398**. The other anchors redefine cumulative outcomes and get a separate `different_anchor` status in the common-cap table. Their scenario-specific optima and frontiers remain in `scenarios.csv` and `frontier.csv`.

The January 2012 primary anchor aligns the first observed pre-tax level to zero for every market and makes subsequent values cumulative growth from a common date. On the published 2007-base series, the 0.10-slack threshold is **0.281499** and the zero-spillover allowance is **0.132236**. Rebasing instead to January 2013 gives **1.552703** and **0.337539**. All three use the same months and donor pool. Market-specific rebasing changes the fit and the post-treatment comparison because synthetic weights average series with different baseline growth.

### Timing within the policy window

British Columbia announced the tax on July 25, 2016. Qualifying Metro Vancouver transfers faced it from August 2 based on title registration, including transfers under earlier purchase agreements. The province reported a concentration of transactions involving foreign nationals on July 29, the last business day before the tax took effect. The new-home index represents prices contractors and buyers agreed to at contract signing, so the index and the tax use different timing. Pavlov, Somerville and Wetzel discuss the signing-to-registration lag and transaction selection in their study of the same tax. The monthly panel cannot align individual contracts and registrations. [Archived BC registration report](https://archive.news.gov.bc.ca/releases/news_releases_2013-2017/2016FIN0041-001774.htm) · [Regulator notice](https://www.bcfsa.ca/about-us/news/message-licensees-government-announces-additional-property-transfer-tax) · [Statistics Canada, August 2016 release](https://www150.statcan.gc.ca/n1/daily-quotidien/161013/dq161013b-eng.htm) · [Pavlov et al., §6](https://onlinelibrary.wiley.com/doi/10.1111/1540-6229.12468)

Keeping the January 2012 anchor, the June 2016 fit endpoint, and the **2.029956** absolute fit cap, the Victoria-down threshold is **1.042178** log points for August and **0.868542** for September. The two-month threshold is **0.955360**. These are three outcomes from the same policy episode. Their differences show sensitivity to the reporting window and do not attribute a change to registration timing. [Monthly thresholds](monthly_policy_window.csv)

## Pre-policy benchmarks

The placebo analysis repeats the treatment-window protocol for every two-month pre-tax block from February–March 2014 through May–June 2016. Each run fits only earlier months and excludes the month immediately preceding the block, as the policy case excludes July 2016. The earliest training set has 24 months. There are **28** windows. The observed gaps under their own minimax weights are positive in **21** windows and at least as large as the actual **+1.766328** in **10**. The median absolute placebo gap is **1.214519** log points. At fit slack 0.10, no placebo window admits zero with spillover fixed to zero. Among the **21** windows with a finite positive Victoria-down threshold, **14** have a threshold at least as large as the actual **0.955360**. At the actual zero-spillover slack of 0.491667, **13 of 28** admit zero. The placebo windows overlap and use different lengths of fit history. These counts provide descriptive pre-tax scale, without a placebo randomization or sampling interpretation.

The rolling fit-slack calibration re-evaluates the no-spillover forecast interval at each window's own optimum plus the given slack. It summarizes whether the observed two-month outcome lies inside that interval and how far it lies outside when missed. Increasing slack to 0.10 reduces the median residual budget needed to absorb the forecast gap from **1.214519** to **0.672834** log points. The median interval width rises to **0.472398**, and **0 of 28** windows bracket zero. At the actual policy window's zero-spillover slack of **0.491667**, **13 of 28** bracket zero, versus **14 of 28** at the median rolling crossing slack of **0.584283**. These summaries show the predictive limits of an in-sample fit allowance.

Fitting once through June 2015 gives a worst error of **0.820647** on training months and **4.596842** on the final 12 pre-tax months. With weights frozen, the **11** overlapping two-month average forecast gaps run from **+1.232524** to **+4.489090** log points. Their median absolute gap is **3.094481**. **10 of 11** reach the actual minimax gap of **+1.766328** and all 11 exceed the default lower endpoint of **+0.732961**. These two-month averages use the same cumulative-index scale and horizon as the policy window. The expanding fits and this longer fixed holdout expose different degrees of forecasting drift.

### Equal-length calibration and backtest

Every two-month target uses the preceding 24 training months and a one-month gap. Forecasts are conditional on observed contemporaneous donor outcomes. The eight disjoint target blocks from March–April 2014 through May–June 2015 select the lowest mean absolute gap among the three existing anchors. January 2012 ranks first at **0.566711** log points, followed by January 2013 at **0.675065** and the published 2007 base at **0.702883**. The budget rule takes the maximum absolute early gap at the selected anchor, giving **0.756354** log points. This retrospective replay fixes the anchor and budget before evaluating the six later nonoverlapping blocks from July–August 2015 through May–June 2016. Each new fit uses the 24 training months available at that origin. [Abadie, p. 397](https://economics.mit.edu/sites/default/files/publications/jel.20191450.pdf#page=7)

The fixed budget covers **0 of 6** later pre-tax forecast gaps, which run from **+1.376472** to **+3.052228** log points. Target periods are disjoint, the training windows overlap, and outcomes can be serially dependent. The coverage count is descriptive. Using the same design for August–September 2016 yields an observed **+1.766328** gap after training on July 2014–June 2016. That observed gap combines any treatment effect and forecasting error. Direct evaluation requires an untreated comparison setting where the target no-tax outcome is observed. [Pre-tax fold estimates](blocked_calibration.csv) · [Observed policy window](policy_window.csv)

### Spatial and temporal pre-policy backtest

We replay the same 24-month fit, one-month gap, eight early target blocks, six later target blocks, and anchor-selection rule with each of the **20** other markets as the focal outcome. Donors are the other markets in the balanced panel, including Vancouver. All outcome and fit dates in this diagnostic are pre-policy. Each early budget is the largest of that market's eight absolute errors at the selected anchor. A second budget for each target market takes the largest early budget across the other markets. This second calculation excludes the target's own errors while allowing its pre-tax history to serve as a donor when fitting another market.

The 20 peers' own budgets cover **92 of 120** later gaps. Vancouver's **0.756354** early budget covers **80 of 120** peer gaps and **0 of 6** of its own. Calgary's early maximum of **5.425164** log points supplies the largest other-market budget for **19 of 20** peer markets and for Vancouver. Removing Calgary from the list of potential budget sources leaves the forecast fits, target markets and test blocks intact. This yields **111 of 120** peer gaps covered and lowers Vancouver's budget to **2.065153**, set by Regina.

The common-anchor rule fixes January 2012 for every market. For each target market, the early reference forecasts exclude that market from both the outcome and the donor pool. Each reference fit uses 19 donors. The budget is the nearest-rank 90th percentile of the 20 reference-market maximum absolute early errors. It stays fixed across the six later blocks, whose target forecasts use all 20 available donors. Shared dates, common donors in the reference fits and overlapping training histories make the empirical fractions descriptive. The 90th percentile here ranks historical market maxima, with no nominal coverage level for a future Vancouver outcome.

| Early budget rule | Later peer gaps covered | Later Vancouver gaps covered | Vancouver budget, log points |
| --- | ---: | ---: | ---: |
| Largest other-market maximum | 118/120 | 6/6 | 5.425164 |
| Largest other-market maximum excluding Calgary as a budget source | 111/120 | 4/6 | 2.065153 |
| Common January 2012 anchor, 90th percentile of other-market maxima | 107/120 | 5/6 | 2.213930 |

The counts above score one best-fit weight vector per window, the one returned by the solver. The main analysis admits every weight vector within the default fit allowance of 0.10 log points, and a later gap then has a range across that set. Scoring each of the 126 later windows at the admissible weights nearest to zero and farthest from zero, with budgets unchanged, gives the following bounds.

| Early budget rule | Later peer gaps covered, single best fit | Covered for some admissible weights | Covered for all admissible weights |
| --- | ---: | ---: | ---: |
| Largest other-market maximum | 118/120 | 120/120 | 118/120 |
| Common January 2012 anchor, 90th percentile of other-market maxima | 107/120 | 109/120 | 98/120 |

Under the common-anchor rule Vancouver's later gaps are covered in **5 of 6** windows for some admissible weights and in **3 of 6** for all of them. The median width of a later gap range at the default allowance is **1.147** log points. The single-weight counts therefore sit inside a range that the choice of weights can move by up to 11 windows. [Common-anchor late folds](spatial_fixed_anchor.csv) list `gap_lower` and `gap_upper` for each window.

All three pooled budgets exceed the **0.732961** needed to admit zero at the default fit cap with zero spillover. The pooled results therefore measure the trade-off between historical error accommodation and the conclusions available in the policy window. [Selected folds](spatial_calibration.csv) · [Market-level summaries](spatial_calibration_markets.csv) · [Common-anchor late folds](spatial_fixed_anchor.csv) · [Early reference maxima](spatial_fixed_anchor_references.csv)

Victoria’s median absolute two-month change before the tax is **0.176848** log points, with a 90th percentile of **0.716967**. **2 of 52** absolute changes reach the default threshold of 0.955360, and no observed two-month fall reaches it. `results.json` also records differences between consecutive two-month averages. All these benchmarks describe observed changes over time. The sensitivity radius instead represents a hypothetical difference between observed and no-tax Victoria prices over August–September 2016.

## Sensitivity to counterfactual prediction error

Let `e` be the difference between Vancouver’s untreated two-month outcome and the weighted untreated donors. The adjusted effect is the observed gap plus the weighted spillover correction minus `e`. An assumed symmetric bound `|e| ≤ B` expands the sharp interval `[L(r), U(r)]` at spillover radius `r` to `[L(r) − B, U(r) + B]`. This follows by independently adding every value in `[−B, B]` to the original attainable interval. The smallest `B` allowing zero with zero spillover is the distance from zero to the original no-spillover interval. A strictly positive gap can be reduced by shifting the treated post outcome downward by `B` and re-solving the same threshold problem. A strictly negative gap can be raised by shifting the outcome upward. Once the two intervals touch, zero spillover suffices and an error at first contact provides a witness even for larger budgets.

| Assumed absolute error bound, log points | Smallest Victoria decline, log points |
| ---: | ---: |
| 0.000000 | 0.955360 |
| 0.366480 | 0.477680 |
| 0.732961 | 0.000000 |
| 1.214519, rolling median absolute forecast gap | 0.000000 |
| 3.094481, fixed holdout median absolute forecast gap | 0.000000 |

At `B = 0.366480`, the original witness weights offset an observed gap of **+0.732961** with a spillover correction of **−0.366480** and a counterfactual prediction error of **+0.366480**. Holding each of the first three budgets fixed across the fit-slack grid gives zero-spillover crossings at **+0.491667**, **+0.295834**, and **+0.100000**, respectively. The historical medians serve as benchmarks for the assumed post-window error bound. The inference still depends on the prediction error assumed for the unobserved post-policy counterfactual. [Fixed-budget frontier slices](counterfactual_error_frontier.csv)

### One viable weight versus simultaneous prediction validity

The comparison fixes the same January 2012 weight set at the **2.029956** absolute cap, then fixes one Victoria shift at a time. At a given shift, suppose the adjusted gaps range from `L` to `U`. Requiring at least one admissible weight with error within `B` gives `[L − B, U + B]`. Requiring one common treatment effect to fit every admissible weight gives `[U − B, L + B]` when its endpoints are ordered. Reversed endpoints mean the simultaneous restriction is infeasible. [Quantifier comparison table](weight_quantifiers.csv) · [Proof and relation to Wei](../paper/method.md)

With zero spillover and the early-block budget **0.756354**, at least one weight allows zero in **[−0.023393, +2.796474]**. The simultaneous interval is **[+1.283766, +1.489315]**. Zero first becomes feasible at budgets of **0.732961** under the at-least-one restriction and **2.040120** under the simultaneous restriction. With the same early-block budget and the fixed Victoria shift **−0.955360**, the simultaneous restriction is infeasible. The late-block misses caution against using this early budget as a dependable error bound. Wei’s method scales each weight’s allowance by its pre-treatment fit and uses a different weight domain and inferential procedure. [Wei, §3.1](https://arxiv.org/html/2608.13466v1#S3.SS1)

## Simulation design

Use a fixed seed of **20261202** and **400** independent replicates per scenario. Each trial has three donors. A shared time shock and alternating unit selectors for the first two donors define the pre-period panel. The treated pre-period trajectory is a convex combination with center weights `(0.55, 0.25, 0.20)` and balanced disturbances whose signs are `(+,+,−,−,0,0)`. The uniform disturbance magnitude is drawn from `[0.01, 0.04]`. The fit constraints thus uniquely attain the center at the optimum. The first two true weights are independently uniform on `[0.40, 0.43]` and `[0.24, 0.26]`. With extra fit slack **0.15**, these true weights are admissible.

The observed post-period donor outcomes are `(0, 0.60, 1)` plus independent uniform noise in `[−0.02, 0.02]`. Draw the true spillover independently from the scenario-specific bounds stored in `simulation.scenario_summary`. The treated observed outcome is the true weighted donor outcome with spillover removed, plus the assigned treatment effect. The modeled spillover radius is **0.35** and is deliberately applied to the wrong donor in one scenario. Compare fit slack alone, spillover with fixed minimax weights, and joint variation in both. Use common draws for those three methods in each trial.

| Scenario | Joint inclusion of true effect | Joint-only erasure of a zero effect | All three sign decisions agree |
|---|---:|---:|---:|
| Sparse downward spillover, zero effect | 100% | 100% | 0% |
| Broad downward spillover, zero effect | 100% | 54.5% | 0% |
| Mixed signed spillover, zero effect | 100% | 0% | 97.75% |
| Wrong exposure group, zero effect | 5.5% | 5.5% | 94.5% |
| Sparse downward spillover, positive effect | 100% | 0% | 100% |
| No actual spillover, positive effect | 100% | 0% | 100% |

An effect-set inclusion indicator checks whether the true effect falls inside the interval. A false sign declaration means the interval lies entirely on a side of zero that differs from the true sign, including exclusion of a true zero. Under the wrong exposure group, the joint interval falsely declares a positive sign in **378 of 400** draws, with Monte Carlo standard error **0.01140** on the probability scale. Under correctly specified sparse contamination, the two restricted analyses falsely declare a positive sign in all 400 null trials, while the joint analysis always admits zero. The broad scenario shows a mixture, with a joint-only erasure frequency of 0.545 and Monte Carlo standard error **0.02490**. The mean unadjusted minimax gap bias in the sparse null design is **+0.260008** in simulated units. The Monte Carlo standard error of this mean, and the interval widths and binomial standard errors for every method, are in `results.json` and `simulation.csv`.

Monte Carlo rates use the standard error `sqrt(p * (1 - p) / n)` and means use the empirical standard deviation divided by `sqrt(n)`. A plug-in standard error of zero at an observed rate of 0% or 100% records the observed trial outcomes. These simulations assess the geometry and behavior of assumption-indexed sets in controlled designs. The rates provide neither sampling coverage for the Vancouver analysis nor evidence of which exposure assumptions hold there.

The [semisynthetic stress study](stress-study.md) uses real pre-policy donor histories and known near-zero effects. It varies post-window weights, the untreated outcome residual, and whether spillovers exceed the modeled budget. It reports interval inclusion, correct signs, wrong signs, abstentions and widths, with paired Monte Carlo comparisons.
