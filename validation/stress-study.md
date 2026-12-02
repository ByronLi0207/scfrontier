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

## Results

Each row summarizes the joint interval over 400 replicates. The two rate columns include one Monte Carlo standard error in percentage points. Widths and their standard errors are in log points.

| Scenario | True-effect inclusion | Wrong sign | Mean width |
| --- | ---: | ---: | ---: |
| Stable positive | 100.00% ± 0.00 pp | 0.00% ± 0.00 pp | 0.9815 ± 0.0246 |
| Stable negative | 100.00% ± 0.00 pp | 0.00% ± 0.00 pp | 0.9815 ± 0.0246 |
| Positive effect with drift | 26.25% ± 2.20 pp | 66.00% ± 2.37 pp | 0.9815 ± 0.0246 |
| Negative effect with drift | 0.00% ± 0.00 pp | 99.75% ± 0.25 pp | 0.9815 ± 0.0246 |
| Negative effect with residual | 80.00% ± 2.00 pp | 3.75% ± 0.95 pp | 0.9815 ± 0.0246 |
| Negative effect with understated cap | 79.75% ± 2.01 pp | 1.75% ± 0.66 pp | 0.9007 ± 0.0238 |
| Negative effect with combined departures | 9.25% ± 1.45 pp | 88.25% ± 1.61 pp | 0.9226 ± 0.0241 |

Under the combined departures, varying only weights gives 1.25% inclusion, 95.75% wrong signs and a mean width of 0.6998. Varying only spillover gives 0.00% inclusion, 100.00% wrong signs and a mean width of 0.1939. The wider joint interval reduces the wrong-sign frequency to 88.25% in this design. In the stable designs, joint inclusion is a check of the implementation because the generating configuration is feasible by construction. [All methods, scenario estimates and standard errors](stress_simulation.csv)

True-effect inclusion counts intervals containing $\tau$. A wrong sign means the interval lies entirely on the side of zero opposite $\tau$. Intervals containing zero are sign-indeterminate. Rate standard errors use $\sqrt{\hat p(1-\hat p)/400}$, and width standard errors use the sample standard deviation divided by $\sqrt{400}$. An observed rate of 0 or 1 yields a plug-in standard error of zero. The reported frequencies describe the specified departures conditional on the retained donor histories. Applying these frequencies to Vancouver would require additional evidence on the post-tax comparison relationship and donor spillovers.

Run `make all` from the repository root to reproduce the study from the source archive, or `make offline` with the retained panel. [Simulation code](../scripts/simulate.py)
