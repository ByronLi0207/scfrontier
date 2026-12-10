# scfrontier

If you use synthetic control to evaluate a policy in one place, scfrontier checks how much the policy would have to affect the comparison places for the estimated effect to be zero. It lets the comparison weights vary within the pre-treatment fit error you allow.

## Install

Use Git and Python 3.11 to 3.13. For example, on macOS or Linux with Python 3.13:

```sh
git clone https://github.com/ByronLi0207/scfrontier
cd scfrontier
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install .
```

## Use

Use a UTF-8 CSV with a header, unique period labels in the first column, and one numeric column per unit. Put rows in time order. Resolve missing values and quote grouped numbers like `"1,200"`. Use donor selection to skip metadata columns.

The first example uses [monthly new-home price indexes for 21 Canadian markets](data/panel.csv).

```sh
scfrontier data/panel.csv --treated Vancouver --fit-end 2016-06 \
  --post 2016-08 2016-09 --log-index 2012-01 --slack 0.1 --decline Victoria
```

```text
Allowing spillover of up to 0.956 log points per donor makes a zero gap possible.
This uses the allowed spillover directions and assumes the corrected comparison predicts the untreated outcome without error.
To check the fit, rerun with --export-series series.csv and open series.csv.

Treated unit: Vancouver, 20 donors
Fit periods: 2012-01 to 2016-06 (54)
Post-period outcome: mean of 2016-08, 2016-09
Values are 100 x log(value / value in 2012-01)

Best fit, largest pre-period error: 1.930
Gap at the best fit (treated minus synthetic): +1.766
Weights: Victoria 0.550, Charlottetown 0.278, Toronto and Oshawa 0.172
With 0.1 more pre-period error allowed, the gap ranges from +0.733 to +2.040
Weights at the threshold: Victoria 0.767, Toronto and Oshawa 0.233
Donor shifts at the threshold (approximate): Victoria -0.955
```

With the chosen fit allowance and zero counterfactual prediction error, allowing Victoria's index to fall by up to 0.956 log points makes a zero effect in Vancouver possible. The displayed cap is rounded up. The example weights and shift use the smaller, unrounded threshold.

| Option | Meaning |
| --- | --- |
| `--treated` | column of the treated unit |
| `--fit-end` | last period used to fit the weights |
| `--post` | distinct periods after `--fit-end`. The outcome is their mean |
| `--log-index PERIOD` | use 100 × log(value / value in PERIOD). The base period must be at or before `--fit-end`, and all values must be positive |
| `--slack` | extra pre-period error allowed beyond the best fit (default 0) |
| `--decline`, `--rise` | donors the treatment may have pushed down or up; with neither, every donor may move in either direction |

Duplicate `--post` periods and a `--log-index` after `--fit-end` exit with code 2, with or without `--export-series`.

By default, all unit columns other than the treated unit are used as donors. Weights are non-negative and sum to one. Fit is measured by the largest absolute pre-period error.

![Smallest decline in Victoria that brings the Vancouver gap to zero, plotted against the extra pre-period fit error allowed. It falls from above 3 log points at no extra error to zero at about 0.49.](docs/frontier.png)

The figure repeats the calculation over a range of `--slack` values. The dashed and dotted lines add a cap on how wrong the synthetic control's prediction may be.

## Compare donor pools at a fixed fit cap

Use `--donors "Harbor East,Hillcrest,Pine Junction"` to start with a named pool, then `--exclude "Harbor East"` to remove a nearby donor. Both take comma-separated column names. Spillover directions apply only to donors that remain.

Use the same `--fit-cap` in both runs to limit the largest absolute pre-period error. Use it in place of `--slack`. Add `--details` to see the fit error, unadjusted gap range, and weights. `Donors` lists the pool used for the analysis, including donors with zero fitted weight.

Run from the cloned repository root. The example uses synthetic monthly station ridership.

```sh
scfrontier examples/monthly-ridership.csv --treated Harbor --fit-end 2025-04 \
  --post 2025-05 2025-06 --exclude "Harbor East" --fit-cap 9
```

```text
No nonnegative donor weights summing to one keep the largest absolute pre-period error within the fit cap of 9.0.
Donors: Hillcrest, Pine Junction
Increase --fit-cap by 1.0 to 10.0 (outcome units) to make the fit feasible.
```

## Export the fitted series

`--export-series PATH` writes the best-fit series to a new CSV. Choose a path that does not exist. The phase marks fit, post, and unused periods.

```sh
scfrontier examples/transit-ridership.csv --treated Harbor --fit-end 2025-02 \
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

- The threshold depends on the allowed fit error, the spillover directions, and the assumption that the spillover-corrected comparison predicts the untreated outcome exactly.
- One treated unit and one post-treatment summary. Run it again for other periods.
- The result depends on which donors are allowed to move, so choose them from knowledge of the setting before looking at the answer.
- Problems with many donors are solved by linear programming and checked in exact arithmetic where that is feasible.

## More

- [STUDY.md](STUDY.md): the Vancouver example in full, with data sources, placebo checks and a simulation.
- [paper/method.md](paper/method.md): the method and its proof.
- After cloning, open `docs/index.html` in a browser to explore the example with a slider.

## Tests

```sh
uv run --locked python -m pytest -q
```

The code is MIT licensed. The housing data are from Statistics Canada, New Housing Price Index (2007=100), table 18-10-0052-01. See the [data notes](data/README.md) and the [Statistics Canada Open Licence](https://www.statcan.gc.ca/en/terms-conditions/open-licence).

Developed with AI coding assistants under the author's direction.
