# Empirical and simulation validation

Run `make all` from the repository root to download and verify the official archive and rebuild the results. Run `make offline` to use the frozen panel. The exact fixture and independent polytope enumeration are described in the [technical note](../paper/method.md). The pinned environment and all analysis code are included in the repository.

| File | Contents |
|---|---|
| [`results.json`](results.json) | Full precision results, definitions, diagnostics, simulation design and frontiers |
| [`scenarios.csv`](scenarios.csv) | Alternative exposure and index treatments at 0.10 log points of extra fitting error |
| [`frontier.csv`](frontier.csv) and [`weights.csv`](weights.csv) | Fit allowance, sharp intervals, thresholds and numeric witnesses for each plotted case |
| [`placebos.csv`](placebos.csv) | Two-month placebo outcomes from expanding training windows |
| [`victoria_volatility.csv`](victoria_volatility.csv) | Signed and absolute two-month changes in Victoria’s new-home price index before the tax |
| [`leave_one_out.csv`](leave_one_out.csv) | Donor omissions evaluated at both a refitted and a common fitting limit |
| [`simulation.csv`](simulation.csv) | Effect-set inclusion, false sign declarations and Monte Carlo error by method and scenario |

## Vancouver witness and restricted comparisons

The smallest worst pre-tax error is **1.929956** log points. The minimax weights give a **+1.766328** log-point observed gap in August–September 2016. At an extra fit allowance of 0.10, the sharp no-spillover interval is **[+0.732961, +2.040120]**. Fixing the minimax weights and permitting a Victoria decline of up to 0.955360 leaves the lower endpoint at **+1.241020**. Jointly varying weights and permitting that decline makes the lower endpoint zero. Holding the minimax weights fixed would require a Victoria decline of **3.212361** log points to erase the gap.

The threshold witness assigns **76.720929%** to Victoria and **23.279071%** to Toronto and Oshawa. Its worst pre-tax error is **2.029956** log points. Its observed gap is **+0.732961** and the weighted spillover correction is **−0.732961**, giving an adjusted gap of zero to numerical precision. Every exported witness is checked against its spillover box, the fit constraint and the zero-gap equation. For positive thresholds the analysis also evaluates the interval at the computed radius and just below it. The no-spillover fit allowance for zero is **0.491667** log points, measured above the optimum.

Victoria is the only other British Columbia market with full coverage in the archival panel. Buyer substitution could put upward pressure on Victoria’s prices. The default downward stress scenario is also worth distinguishing because Gordon documents co-movement in Victoria and Vancouver’s resale markets during the regional slowdown. The time span and resale outcomes in that study differ from this two-month new-home exercise. [Gordon, Figure 13](https://doi.org/10.3138/cpp.2019-009)

At allowance 0.10, Victoria rising admits no finite erasure threshold. The symmetric Victoria scenario gives the same threshold as Victoria falling. The western stress scenario allows Victoria, Calgary, Edmonton and Saskatoon to fall, each by up to the chosen radius. The mixed scenario allows Victoria to fall and Calgary and Edmonton to rise. Both yield 0.955360 at the default allowance. An attaining set of weights in both scenarios is the Victoria/Toronto and Oshawa pair. These wider sets are stress scenarios based on geography. Omitting Victoria altogether worsens the best fit to **2.500398**, rendering the original absolute fit limit infeasible. With the donor pool refitted, zero needs **1.419158** log points of fit slack alone. Without Toronto and Oshawa, the original absolute fit limit is also infeasible, and the radius at the refitted limit plus 0.10 is **2.158888**. The full leave-one-out table shows which comparisons change when the fit cap changes with the donor pool.

The January 2012 primary anchor aligns the first observed pre-tax level to zero for every market and makes subsequent values cumulative growth from a common date. On the published 2007-base series, the 0.10-slack threshold is **0.281499** and the zero-spillover allowance is **0.132236**. Rebasing instead to January 2013 gives **1.552703** and **0.337539**. All three use the same months and donor pool. Market-specific rebasing changes the fit and the post-treatment comparison because synthetic weights average series with different baseline growth.

## Pre-policy benchmarks

The placebo analysis repeats the treatment-window protocol for every two-month pre-tax block from February–March 2014 through May–June 2016. Each run fits only earlier months and excludes the month immediately preceding the block, as the policy case excludes July 2016. The earliest training set has 24 months. There are **28** windows. The observed gaps under their own minimax weights are positive in **21** windows and at least as large as the actual **+1.766328** in **10**. The median absolute placebo gap is **1.214519** log points. At fit slack 0.10, no placebo window admits zero with spillover fixed to zero. At the actual zero-spillover slack of 0.491667, **13 of 28** admit zero. The placebo windows overlap and use different lengths of fit history. These counts provide descriptive pre-tax scale, without a placebo randomization or sampling interpretation.

Fitting through June 2015 gives a worst error of **0.820647** on training months and **4.596842** on the final 12 pre-tax months. This check uses a one-year maximum out-of-sample error. The horizontal axis of the main chart is an additive in-sample tolerance. The fit-window strength required to regard any admissible comparison as a credible no-tax counterfactual therefore remains an empirical question.

Victoria’s median absolute two-month change before the tax is **0.176848** log points, with a 90th percentile of **0.716967**. **2 of 52** absolute changes reach the default threshold of 0.955360, and no observed two-month fall reaches it. `results.json` also records differences between consecutive two-month averages. All these benchmarks describe observed changes over time. The sensitivity radius instead represents a hypothetical difference between observed and no-tax Victoria prices over August–September 2016.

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
