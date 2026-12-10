# Using scfrontier

Run the command-line examples from the repository root after [installing scfrontier](../README.md#install).

## Pick the treated unit and periods

Pass the panel CSV path before the options. The [Vancouver example](../README.md#check-how-much-spillover-would-erase-the-gap) shows a complete command.

| Option | Meaning |
| --- | --- |
| `--treated` | column of the treated unit |
| `--fit-end` | last period used to fit the weights |
| `--post` | distinct periods after `--fit-end`. The outcome is their mean |

## Choose a scale, fit allowance, and spillover directions

| Option | Meaning |
| --- | --- |
| `--log-index PERIOD` | use 100 × log(value / value in PERIOD). The base period must be at or before `--fit-end`, and all values must be positive |
| `--units LABEL` | name the units in a report on the original scale, for example `--units "packs per person"` |
| `--slack` | extra pre-period error allowed beyond the best fit (default 0) |
| `--decline`, `--rise` | donors the treatment may have pushed down or up. Repeat an option to add donor names. With neither option, every donor may move in either direction |

Use each single-value option once. Duplicate `--post` periods and a `--log-index` after `--fit-end` also exit with code 2.

## Compare donor pools at a fixed fit cap

Use the included `examples/monthly-ridership.csv` for this comparison. Use `--donors "Harbor East,Hillcrest,Pine Junction"` to start with a named pool, then `--exclude "Harbor East"` to remove a nearby donor. Both take comma-separated column names. Repeat either option to add names to its list. Spillover directions apply only to donors that remain.

Use the same `--fit-cap` in both runs to compare pools at the same largest allowed absolute pre-period error. Use `--fit-cap` in place of `--slack`. Feasible reports include the fit error, weights, allowed spillover directions, and the gap range without spillover. The donor list includes units with zero fitted weight. It appears when you specify a donor pool or fit cap, or when you add `--details`.

The example uses synthetic monthly station ridership. First run with the full donor pool.

```sh
scfrontier examples/monthly-ridership.csv --treated Harbor --fit-end 2025-04 \
  --post 2025-05 2025-06 --fit-cap 9
```

The first line of the output:

```text
Allowing spillover of up to 5.650 outcome units per donor makes a zero gap possible.
```

Remove Harbor East and keep the fit cap at 9.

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

`--export-series PATH` writes a new CSV using one set of weights that achieves the best pre-period fit. Equally good fits can give different gaps. Choose a path that does not exist. The phase marks fit, post, and unused periods.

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

## Export a spillover scenario table

This example uses simulated monthly truck counts from `examples/bridge-scenarios.csv`. NorthBridge starts charging a toll in January 2025. Use a fit cap of 50 trucks per weekday and allow only EastFree and WestFree to gain traffic from the toll. [Example panel](../examples/bridge-scenarios.csv)

```sh
scfrontier examples/bridge-scenarios.csv --treated NorthBridge --fit-end 2024-12 \
  --post 2025-01 2025-02 2025-03 --fit-cap 50 --rise EastFree WestFree \
  --units "trucks per weekday" --spillover-caps 0 150 250 --export-scenarios scenarios.md
```

```text
Zero is possible at 1 of 3 spillover caps.
Wrote scenarios to scenarios.md
```

Open `scenarios.md` to see this report.

- **Input file** bridge-scenarios.csv
- **Treated unit** NorthBridge
- **Fit start** 2024-09
- **Fit end** 2024-12
- **Post periods** 2025-01, 2025-02, 2025-03
- **Units** trucks per weekday
- **Donors** EastFree, WestFree, RidgeBridge
- **Donors allowed to rise** EastFree, WestFree
- **Donors allowed to decline** None
- **Largest absolute pre-period error** 0.0 at the best fit, 50.0 allowed

The gap averages the observed minus the spillover-adjusted synthetic outcome over the post periods. The calculation assumes the corrected comparison predicts the untreated outcome without error. Bounds are rounded for display.

| Spillover cap per donor | Lowest gap | Highest gap | Includes zero |
| ---: | ---: | ---: | --- |
| 0.0 | -175.0 | -160.0 | No |
| 150.0 | -175.0 | -47.5 | No |
| 250.0 | -175.0 | 27.5 | Yes |

Give the outcome units with `--units` or use `--log-index` for log points. To get a full-precision CSV, run the same command with `--export-scenarios scenarios.csv`. The CSV omits columns with no values.

Sort rows from earliest to latest. The scenario command checks this when every period uses an ISO month or date (`YYYY-MM` or `YYYY-MM-DD`) or a slash date (`YYYY/MM/DD` or U.S. `MM/DD/YYYY`). Use the period labels from the panel when you set `--fit-end` and `--post`.

## Prepare a monthly toll report

The [example panel](../examples/toll-monthly.csv) contains simulated truck counts for 10 fictional screenlines over 39 months. If your source has one row per station and month, pivot `avg_weekday_hgv` with `month` as rows and `screenline_id` as columns. Keep the original station IDs and confirm the values use the same unit.

In this example, NB01 starts charging a toll in January 2026. Fit through December 2025 and allow traffic gains at EB02 and WB03. Add `--export-series` to save the fitted series and scenario table in the same run. Choose a new path for each file.

```sh
scfrontier examples/toll-monthly.csv --treated NB01 --fit-end 2025-12 \
  --post 2026-01 2026-02 2026-03 --fit-cap 60 --rise EB02 WB03 \
  --units "trucks per weekday" --spillover-caps 0 100 200 400 \
  --export-scenarios toll-2026q1.md --export-series toll-fit.csv
```

```text
Zero is possible at 2 of 4 spillover caps.
Wrote scenarios to toll-2026q1.md
Wrote series for one best fit to toll-fit.csv
```

`toll-2026q1.md` records the input file, station IDs, months, units, fit errors, and prediction assumption. It includes this table.

| Spillover cap per donor | Lowest gap | Highest gap | Includes zero |
| ---: | ---: | ---: | --- |
| 0.0 | -218.7 | -18.8 | No |
| 100.0 | -218.7 | -18.8 | No |
| 200.0 | -218.7 | 16.0 | Yes |
| 400.0 | -218.7 | 216.0 | Yes |

The CSV gives the observed and synthetic paths for one best fit before any spillover adjustment. Use it to plot the fit. The scenario table varies the weights and spillover within the limits you set.

To join `toll-fit.csv` back to the source, match `period` to `month` and use **Treated unit** from `toll-2026q1.md` as `screenline_id` and **Units** for the outcome.

## Run the analysis from Python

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
| `breakdown(tolerance, ...)` | a result with the smallest `radius` that admits a zero gap, plus the weights and shifts that attain it. If no radius works, `radius`, `weights`, and `spillover` are `None`. The `status` is `wrong_direction` if only the opposite direction has weighted exposure, or `no_exposure` if neither direction has weighted exposure |
| `tolerance_to_zero()` | the smallest pre-period error at which zero is attainable with no spillover, or `None` if no such fit exists |

## Explore the Vancouver study

![Smallest decline in Victoria that brings the Vancouver gap to zero, plotted against the extra pre-period fit error allowed. It falls from above 3 log points at no extra error to zero at about 0.49.](frontier.png)

The figure repeats the calculation over a range of `--slack` values. The dashed and dotted lines add a cap on how wrong the synthetic control's prediction may be.

- [STUDY.md](../STUDY.md): the Vancouver example in full, with data sources, placebo checks and a simulation.
- [paper/method.md](../paper/method.md): the method and its proof.
- After cloning, open [`docs/index.html`](index.html) in a browser to explore the example with a slider.
