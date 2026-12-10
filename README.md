# scfrontier

A sensitivity check for synthetic-control estimates. It answers one question: how much would the treatment have had to spill over onto the donor units for the estimated effect to be zero?

A synthetic control assumes the donors were not affected by the treatment. When a donor is a close neighbour of the treated unit, that is often doubtful. This package computes the smallest spillover on chosen donors that brings the estimated gap to zero, while also letting the donor weights vary among all weights that fit the pre-treatment data nearly as well as the best ones.

## Install

```sh
pip install git+https://github.com/ByronLi0207/scfrontier
```

Python 3.11 to 3.13, with NumPy and SciPy.

## Use

The input is a CSV with period labels in the first column and one column per unit. The repository's [data/panel.csv](data/panel.csv) is a monthly new-home price index for 21 Canadian markets.

```sh
scfrontier data/panel.csv --treated Vancouver --fit-end 2016-06 \
  --post 2016-08 2016-09 --log-index 2012-01 --slack 0.1 --decline Victoria
```

```text
Treated unit: Vancouver; 20 donors
Fit periods: 2012-01 to 2016-06 (54); outcome: mean of 2016-08, 2016-09
Values are 100 x log(value / value in 2012-01)

Best fit, largest pre-period error: 1.930
Gap at the best fit (treated minus synthetic): +1.766
Weights: Victoria 0.550, Charlottetown 0.278, Toronto and Oshawa 0.172
With 0.1 more pre-period error allowed, the gap ranges from +0.733 to +2.040

Smallest spillover that brings the gap to zero: 0.955
  at weights: Victoria 0.767, Toronto and Oshawa 0.233
  shift in those donors' outcomes: Victoria -0.955
```

Read the last block as: if the tax in Vancouver also lowered Victoria's index by 0.955 log points or more, the data are consistent with no effect in Vancouver.

| Option | Meaning |
| --- | --- |
| `--treated` | column of the treated unit |
| `--fit-end` | last period used to fit the weights |
| `--post` | post-treatment periods; the outcome is their mean |
| `--log-index PERIOD` | use 100 × log(value / value in PERIOD) instead of the raw values |
| `--slack` | extra pre-period error allowed beyond the best fit (default 0) |
| `--decline`, `--rise` | donors the treatment may have pushed down or up; with neither, every donor may move in either direction |

Weights are non-negative and sum to one. Fit is measured by the largest absolute pre-period error.

![Smallest decline in Victoria that brings the Vancouver gap to zero, plotted against the extra pre-period fit error allowed. It falls from above 3 log points at no extra error to zero at about 0.49.](docs/frontier.png)

The figure repeats the calculation over a range of `--slack` values. The dashed and dotted lines add a cap on how wrong the synthetic control's prediction may be.

## Export the fitted series

`--export-series PATH` writes one row per period using the best-fit weights and the same outcome scale as the report. The phase marks fit periods, selected post periods, and unused periods.
Copy [the example monthly transit counts](examples/transit-ridership.csv) into your working directory.

```sh
scfrontier transit-ridership.csv --treated Harbor --fit-end 2025-02 \
  --post 2025-04 2025-06 --decline "South Line" --export-series series.csv >/dev/null
cat series.csv
```

```csv
period,phase,treated,synthetic,gap
2025-01,fit,1310.0,1300.0,10.0
2025-02,fit,1390.0,1400.0,-10.0
2025-03,unused,1510.0,1500.0,10.0
2025-04,post,1640.0,1600.0,40.0
2025-05,unused,1650.0,1700.0,-50.0
2025-06,post,1850.0,1800.0,50.0
```

## From Python

```python
from scfrontier import SyntheticControl

model = SyntheticControl(
    treated_pre=[0.5], donor_pre=[[1.0, 0.0]],
    treated_post=0.7, donor_post=[0.0, 1.0],
)
best_error, weights = model.fit()
result = model.breakdown(best_error + 0.1, lower_exposure=[1.0, 0.0])
print(round(result.radius, 6), result.weights)   # 0.25 [0.4 0.6]
```

| Method | Returns |
| --- | --- |
| `fit()` | the smallest attainable pre-period error and one set of weights that attains it |
| `gap_range(tolerance, radius=0, ...)` | the lowest and highest gap over all weights within `tolerance`, with donor shifts up to `radius` |
| `breakdown(tolerance, ...)` | the smallest `radius` at which a gap of zero becomes attainable, with the weights and shifts that attain it |
| `tolerance_to_zero()` | the smallest pre-period error at which zero is attainable with no spillover |

## Limits

- This is a sensitivity analysis. It says how large a spillover would have to be, not how large it was.
- One treated unit and one post-treatment summary. Run it again for other periods.
- The result depends on which donors are allowed to move, so choose them from knowledge of the setting before looking at the answer.
- Problems with many donors are solved by linear programming and checked in exact arithmetic where that is feasible.

## More

- [STUDY.md](STUDY.md): the Vancouver example in full, with data sources, placebo checks and a simulation.
- [paper/method.md](paper/method.md): the method and its proof.
- [docs/index.html](docs/index.html): the same example as a page with a slider, which runs from a local copy.

## Tests

```sh
uv run --locked python -m pytest -q
```

MIT license for the code. The price index is from Statistics Canada; see [data/README.md](data/README.md).

Developed with AI coding assistants under the author's direction.
