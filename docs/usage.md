# Using scfrontier

Run the command-line examples from the repository root after [installing scfrontier](../README.md#install). Most examples show an excerpt of the report.

## Prepare the input CSV

- Use a UTF-8 CSV with a header, unique period labels in the first column, and one numeric column per unit.
- Put rows in time order. The CLI checks this when all labels use ISO months (`YYYY-MM`) or all use ISO dates (`YYYY-MM-DD`).
- Resolve missing values. Use a dot for decimals, and quote thousands groups like `"1,200"`.
- Use [donor selection](#choose-or-drop-donors) to skip metadata columns.

## Pick the treated unit and periods

Pass the panel CSV path before the options. The [Vancouver example](../README.md#check-how-much-spillover-would-erase-the-gap) shows a complete command.

| Option | Meaning |
| --- | --- |
| `--treated` | column of the treated unit |
| `--fit-end` | last period used to fit the weights |
| `--post` | distinct periods after `--fit-end`. The outcome is their mean |

The quick example fits the simulated toll panel through December and checks January alone.

```sh
scfrontier examples/toll-monthly.csv --treated NB01 --fit-end 2025-12 --post 2026-01
```

```text
Allowing spillover of up to 102.112 outcome units per donor makes a zero gap possible.
```

In the simulated transit panel, check the mean of April and June.

```sh
scfrontier examples/transit-ridership.csv --treated Harbor --fit-end 2025-02 \
  --post 2025-04 2025-06
```

```text
Treated unit: Harbor, 2 donors
Fit periods: 2025-01 to 2025-02 (2)
Post-period outcome: mean of 2025-04, 2025-06
```

## Choose a scale, fit allowance, and spillover directions

| Option | Meaning |
| --- | --- |
| `--log-index PERIOD` | use 100 × log(value / value in PERIOD). The base period must be at or before `--fit-end`, and all values must be positive |
| `--units LABEL` | name the units in a report on the original scale, for example `--units "packs per person"` |
| `--slack` | extra pre-period error allowed beyond the best fit (default 0) |
| `--decline`, `--rise` | donors the treatment may have pushed down or up. Repeat an option to add donor names. With neither option, every donor may move in either direction |

Use each single-value option once. Duplicate `--post` periods and a `--log-index` after `--fit-end` also exit with code 2.

### Use a log scale

```sh
scfrontier data/panel.csv --treated Vancouver --fit-end 2016-06 \
  --post 2016-08 2016-09 --log-index 2012-01
```

```text
Allowing spillover of up to 1.767 log points per donor makes a zero gap possible.
```

### Allow more pre-period error

The quick example uses the raw index and checks August alone.

```sh
scfrontier data/panel.csv --treated Vancouver --fit-end 2016-06 --post 2016-08 --slack 0.1
```

```text
Allowing spillover of up to 0.488 outcome units per donor makes a zero gap possible.
```

On the log scale, `--slack 0.1` allows 0.1 log points of extra fit error. Use both post periods to check their mean.

```sh
scfrontier data/panel.csv --treated Vancouver --fit-end 2016-06 \
  --post 2016-08 2016-09 --log-index 2012-01 --slack 0.1
```

```text
Allowing spillover of up to 0.733 log points per donor makes a zero gap possible.
```

### Set spillover directions

Allow only Victoria to decline. This run uses the best fit error as the cap.

```sh
scfrontier data/panel.csv --treated Vancouver --fit-end 2016-06 \
  --post 2016-08 2016-09 --log-index 2012-01 --decline Victoria
```

```text
Allowing spillover of up to 3.213 log points per donor makes a zero gap possible.
Pre-period fit cap: 1.930
Donors allowed to decline: Victoria
Donors allowed to rise: none
```

## Compare donor pools at a fixed fit cap

Use the same `--fit-cap` in both runs to compare pools at the same largest allowed absolute pre-period error. Use `--fit-cap` in place of `--slack`. Feasible reports include the fit error, weights, allowed spillover directions, and the gap range without spillover. The donor list includes units with zero fitted weight. It appears when you specify a donor pool or fit cap, or when you add `--details`.

The quick example sets a cap of 2 points on the raw Vancouver index and checks August alone.

```sh
scfrontier data/panel.csv --treated Vancouver --fit-end 2016-06 --post 2016-08 --fit-cap 2
```

```text
A gap of zero is possible within the allowed fit error, without spillover.
```

To compare two pools at the same cap, use the simulated monthly station ridership. First run with the full donor pool.

```sh
scfrontier examples/monthly-ridership.csv --treated Harbor --fit-end 2025-04 \
  --post 2025-05 2025-06 --fit-cap 9
```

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

The command exits with status 1 when the fit cap is too low for the selected donor pool. Use the suggested cap to retry.

### Choose or drop donors

Use `--donors` and `--exclude` with comma-separated column names. Repeat either option to add names to its list. Spillover directions apply only to donors that remain.

Start with three named donors, then drop Harbor East. This run uses the best fit error in the remaining pool as the cap.

```sh
scfrontier examples/monthly-ridership.csv --treated Harbor --fit-end 2025-04 \
  --post 2025-05 2025-06 --donors "Harbor East,Hillcrest,Pine Junction" \
  --exclude "Harbor East"
```

```text
Allowing spillover of up to 56.000 outcome units per donor makes a zero gap possible.
Donors: Hillcrest, Pine Junction
```

### List every donor

Use `--details` to show the full donor list, including cities with zero fitted weight.

```sh
scfrontier data/panel.csv --treated Vancouver --fit-end 2016-06 --post 2016-08 --details
```

```text
Allowing spillover of up to 1.136 outcome units per donor makes a zero gap possible.
Donors: Calgary, Charlottetown, Edmonton, Greater Sudbury and Thunder Bay, Halifax, Hamilton, Kitchener-Cambridge-Waterloo, London, Montréal, Ottawa-Gatineau, Québec, Regina, 'Saint John, Fredericton, and Moncton', Saskatoon, St. Catharines-Niagara, St. John's, Toronto and Oshawa, Victoria, Windsor, Winnipeg
```

The same flag also works with monthly station ridership.

```sh
scfrontier examples/monthly-ridership.csv --treated Harbor --fit-end 2025-04 \
  --post 2025-05 2025-06 --details
```

```text
Allowing spillover of up to 29.500 outcome units per donor makes a zero gap possible.
Donors: Harbor East, Hillcrest, Pine Junction
```

## Export the fitted series

`--export-series PATH` writes a new CSV using one set of weights that achieves the best pre-period fit. Equally good fits can give different gaps. Choose a path that does not exist. The phase marks fit, post, and unused periods. The `treated` column is the observed value. Join by `period` and `treated_unit`. The `units` column uses the `--units` label, `log points` with `--log-index`, or `outcome units` by default. CSV exports use UTF-8 with a byte order mark for Excel.

```sh
scfrontier examples/transit-ridership.csv --treated Harbor --fit-end 2025-02 \
  --post 2025-04 2025-06 --decline "South Line" --export-series series.csv && cat series.csv
```

The report includes `Wrote series for one best fit to series.csv`. The command then prints the CSV.

```csv
period,phase,treated,synthetic,gap,treated_unit,units
2025-01,fit,1310.0,1300.0,10.0,Harbor,outcome units
2025-02,fit,1390.0,1400.0,-10.0,Harbor,outcome units
2025-03,unused,1510.0,1500.0,10.0,Harbor,outcome units
2025-04,post,1640.0,1600.0,40.0,Harbor,outcome units
2025-05,unused,1650.0,1700.0,-50.0,Harbor,outcome units
2025-06,post,1850.0,1800.0,50.0,Harbor,outcome units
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

`toll-2026q1.md` records the input file, station IDs, months, units, fit errors, and prediction assumption. It includes these lines and the scenario table.

- **Fitted series file** toll-fit.csv
- **Largest absolute pre-period error** 25.1 at the best fit, 60.0 allowed

| Spillover cap per donor | Lowest gap | Highest gap | Includes zero |
| ---: | ---: | ---: | --- |
| 0.0 | -218.7 | -18.8 | No |
| 100.0 | -218.7 | -18.8 | No |
| 200.0 | -218.7 | 16.0 | Yes |
| 400.0 | -218.7 | 216.0 | Yes |

The CSV gives the observed and synthetic paths for one best fit before any spillover adjustment. Use it to plot the fit. The scenario table varies the weights and spillover within the limits you set.

To join `toll-fit.csv` back to the source, match `period` to `month` and `treated_unit` to `screenline_id`. The CSV includes the outcome units.

## Check prediction error across quarters

The [simulated traffic panel](../examples/toll-quarterly-counts.csv) has 69 months and 12 fictional screenlines. Each value is a monthly average of heavy trucks per weekday. The panel is in wide form, with `month` as the first column and the original screenline IDs as columns. The [window file](../examples/toll-quarterly-windows.csv) lists the first three quarters after NB01 starts charging a toll in January 2026.

```sh
scfrontier examples/toll-quarterly-counts.csv --treated NB01 --fit-end 2025-12 \
  --windows examples/toll-quarterly-windows.csv --fit-cap 60 --rise EB02 WB03 \
  --units "trucks per weekday" --spillover-caps 0 50 100 200 \
  --holdout 2025-10 2025-12 --prediction-errors 0 32 --export-scenarios quarterly-toll.md
```

```text
Zero is possible in 7 of 24 scenarios.
Holdout mean gap: +32.334 trucks per weekday.
Wrote scenarios to quarterly-toll.md
```

The report records the screenline ID, units, source files and fit settings above the table. These rows show how the conclusion changes in Q3 at 50 extra trucks per weekday at each eligible donor.

| Quarter | Spillover cap per donor | Prediction error | Lowest gap | Highest gap | Includes zero |
| --- | ---: | ---: | ---: | ---: | --- |
| 2026 Q3 | 50.0 | 0.0 | -159.3 | -20.6 | No |
| 2026 Q3 | 50.0 | 32.0 | -191.3 | 11.4 | Yes |

- `--holdout START END` checks the mean observed minus synthetic gap from START through END. It fits one set of weights on the rows before START. END must be on or before `--fit-end`. The scenario fit still uses all rows through `--fit-end`. With `--log-index`, use a base period before START.
- `--prediction-errors` gives one or more nonnegative amounts in the outcome units. Each amount widens the interval by that amount on both ends. Use zero as a baseline and treat the holdout gap as a guide when choosing what to test. [Prediction error method](../paper/method.md#a-separate-counterfactual-prediction-error-budget)
- `--windows` reads `quarter,post_start,post_end` and uses every panel row from start through end. Save the file as UTF-8 CSV. Endpoints must match periods in the panel. Daily endpoints may use ISO dates, `YYYY/MM/DD`, or U.S. `MM/DD/YYYY`. For monthly data, use `YYYY-MM`. To check just one window, use `--post 2026-07 2026-08 2026-09` in place of `--windows` and its path.
- Use a `.csv` path in `--export-scenarios` for a spreadsheet-ready file with full-precision values, quarter dates, station and units. Choose one output path per report.

## Check California cigarette sales

The [California tobacco case](case-california-tobacco.md#run-the-check) shows the full command and output for the check with Arizona, Nevada, and Oregon. It uses annual cigarette sales from the CDC.

## Run the analysis from Python

Run a small fit from the shell.

```sh
python -c \
  'from scfrontier import SyntheticControl; model = SyntheticControl([0.5], [[1, 0]], 0.7, [0, 1]); print(model.fit())'
```

```text
(0.0, array([0.5, 0.5]))
```

Use the Python API to find the spillover threshold for a given fit allowance.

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

With the fit allowance in the README example and zero prediction error, a fall of up to 0.956 log points in Victoria can bring Vancouver's estimated effect to zero. The report rounds the cap up. The example weights and shift use the unrounded threshold.

Open the [interactive study](index.html) from the repository root.

```sh
python -c \
  'import webbrowser; from pathlib import Path; page = Path("docs/index.html"); url = page.resolve().as_uri(); webbrowser.open(url)'
```

The command opens the study in a browser without printing a report. The page shows the threshold as you move the fit allowance slider.

- [STUDY.md](../STUDY.md): the Vancouver example in full, with data sources, placebo checks and a simulation.
- [paper/method.md](../paper/method.md): the method and its proof.

## Understand the limits

- The threshold assumes the spillover-corrected comparison predicts the untreated outcome exactly. Use scenario tables with `--prediction-errors` to check other assumptions.
- Each run checks one treated unit. Use `--windows` to check several post-treatment summaries with the same fit settings.
- Choose which donors can move based on knowledge of the setting before looking at the answer.
- Problems with many donors are solved by linear programming and checked in exact arithmetic where feasible.
- By default, all unit columns other than the treated unit are used as donors. Weights are non-negative and sum to one. Fit is measured by the largest absolute pre-period error.
