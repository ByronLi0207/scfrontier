# Using scfrontier

Run the command-line examples from the repository root after [installing scfrontier](../README.md#install). Most examples show an excerpt of the report.

## Prepare the input CSV

- For a wide panel, use a UTF-8 CSV with a header and one row per period. A UTF-8 byte order mark and unnamed, empty columns at the end are fine. Put unique period labels in the first column and give each unit its own numeric column.
- Put rows in time order. The command checks the order when all labels are valid `YYYY-MM` months or all are valid `YYYY-MM-DD` dates. With `--export-scenarios`, it checks the order when every label uses any of those formats or a slash date (`YYYY/MM/DD` or U.S. `MM/DD/YYYY`). Before saving a day-first spreadsheet export, format its dates as `YYYY-MM-DD`, such as `2026-11-30` for `30/11/2026`. Use the labels from your CSV in `--fit-end` and `--post`.
- Fill in missing observations. If a period is outside the fit and outcome windows, you can remove its entire row from the analysis CSV. Use a dot for decimals, and quote thousands groups like `"1,200"`.
- Use [donor selection](#choose-or-drop-donors) to skip metadata columns. Copy unit and donor names from the CSV header.

Use `--sort-periods` for a wide dashboard export with the latest rows first. Use the same date format throughout the period column: `YYYY-MM` for months or `YYYY-MM-DD` for dates.

```sh
scfrontier examples/weekly-zone-demand.csv --sort-periods --treated 'Cedar Zone' \
  --fit-end 2026-11-08 --post 2026-11-22 2026-11-29 --rise 'Canal Zone' --units 'm3/week' \
  --export-series water-fit.csv
```

```text
Allowing spillover of up to 180.000 m3/week per donor makes a zero gap possible.
Fit periods: 2026-10-18 to 2026-11-08 (4)
Gap at one best fit (treated minus synthetic): -90.000
```

For a long CSV with one observation per unit and period, pass `--long UNIT,PERIOD,VALUE` with the three source headers. The report lists the headers used, giving exact names priority over unique matches that differ by case, spaces, underscores, or hyphens, and the command ignores other columns. Quote a header with commas or significant surrounding spaces inside the argument, as in `--long 'Station,Month," Tonnage "'`.

For exports that include several readings per unit and period, use `--long-filter COLUMN VALUE` to select one category before the panel checks. The same exact-header priority applies, and the terminal report and scenario exports record the resolved filter, which matches trimmed CSV cells case-sensitively.

In this simulated weekly electricity export, choose whole-building grid imports and use North Branch as the only donor allowed to gain load.

```sh
scfrontier examples/weekly-building-electricity.csv --long 'Building,Week Ending,kWh' \
  --long-filter 'Meter Channel' GRID_IMPORT --treated 'Orchard Branch' --fit-end 2026-11-08 \
  --post 2026-11-22 2026-11-29 2026-12-06 --rise 'North Branch' --units 'kWh/week' \
  --spillover-caps 0 1000 1400 --export-scenarios electricity-scenarios.md --export-series electricity-series.csv
```

```text
Zero is possible at 1 of 3 spillover caps.
Wrote scenarios to electricity-scenarios.md
Wrote series for one best fit to electricity-series.csv
Read long CSV using 'Building' for units, 'Week Ending' for periods, and 'kWh' for values.
Long CSV filter: 'Meter Channel' = 'GRID_IMPORT'
```

Repeat `--long-filter` for different columns to keep rows that match every condition. In this simulated dining hall export, select dinner plate waste before comparing the trayless pilot at Maple Hall.

```sh
scfrontier examples/weekly-dining-waste.csv --long 'Hall,Week Ending,Kilograms' \
  --long-filter 'Waste Stream' PLATE_WASTE --long-filter 'Meal Period' DINNER \
  --treated 'Maple Hall' --fit-end 2026-11-08 --post 2026-11-22 2026-11-29 \
  --rise 'River Hall' --units 'kg/week' --spillover-caps 0 10 18 --export-scenarios dining.csv
```

```text
Zero is possible at 1 of 3 spillover caps.
Wrote scenarios to dining.csv
Read long CSV using 'Hall' for units, 'Week Ending' for periods, and 'Kilograms' for values.
Long CSV filter: 'Waste Stream' = 'PLATE_WASTE' and 'Meal Period' = 'DINNER'
```

The command checks recognized calendar date formats even alongside milestones. It sorts periods when all labels use those formats. If the file uses milestones or other custom labels, list the first appearances of all periods in time order.

A long CSV with ISO week labels throughout, such as `2025-W52` and `2026-W01`, is sorted from earliest to latest and checked for valid week numbers. Use the original `YYYY-Www` labels in period arguments and when joining the fitted series to the weekly report.

```sh
scfrontier examples/weekly-bikeshare-trips.csv --long start_station_name,iso_week,completed_trips \
  --treated 'Market Loop' --fit-end 2025-W52 --post 2026-W02 2026-W03 \
  --decline 'Canal Steps' --units 'trips/week' --export-series bikeshare-fit.csv
```

```text
Allowing spillover of up to 60.000 trips/week per donor makes a zero gap possible.
Fit periods: 2025-W49 to 2025-W52 (4)
Gap at one best fit (treated minus synthetic): +30.000
```

Add `--long-day-first` when the period column uses day/month/year throughout, as in this simulated ambulance dispatch export. Period arguments, window files, and reports use the resulting `YYYY-MM-DD` labels.

```sh
scfrontier examples/weekly-response-times.csv --long 'Dispatch Zone,Week Ending,Mean Response (min)' \
  --long-day-first --treated 'Central Dispatch' --fit-end 2026-11-08 --post 2026-11-22 2026-11-29 \
  --rise 'East Dispatch' --units 'minutes' --export-series response-fit.csv
```

```text
Allowing spillover of up to 6.000 minutes per donor makes a zero gap possible.
Long CSV periods: day-first dates converted to YYYY-MM-DD.
Gap at one best fit (treated minus synthetic): -3.000
```

The default long CSV format uses a decimal point. It reads a quoted value such as `"1,250"` as a thousands group.

For a long spreadsheet export with semicolon separators and decimal commas, add `--long-decimal-comma`. Outcome values can use spaces for thousands groups, as in `1 200,25`. Keep the three names in `--long` comma-separated.

```sh
scfrontier examples/weekly-pickup-sales.csv --long 'Store,Week Ending,Net Sales' --long-decimal-comma \
  --treated 'Market Square' --fit-end 2026-11-08 --post 2026-11-22 2026-11-29 \
  --decline Riverside --units 'thousand CAD/week'
```

```text
Allowing spillover of up to 8.500 thousand CAD/week per donor makes a zero gap possible.
Long CSV format: semicolon separator, decimal comma.
Gap at one best fit (treated minus synthetic): +4.250
```

## Pick the treated unit and periods

Pass the panel CSV path before the options. The [Vancouver example](../README.md#check-how-much-spillover-would-erase-the-gap) shows a complete command.

| Option | Meaning |
| --- | --- |
| `--treated` | treated unit name from a wide header or the long unit column |
| `--fit-end` | last period used to fit the weights |
| `--post` | distinct periods after `--fit-end`. The outcome is their mean |

The quick example reads the simulated long toll ledger directly, fits through December, and checks January alone.

```sh
scfrontier examples/toll-monthly-ledger.csv --long screenline_id,report_month,avg_weekday_hgv \
  --treated NB01 --fit-end 2025-12 --post 2026-01 --units "trucks per weekday"
```

```text
Allowing spillover of up to 102.112 trucks per weekday per donor makes a zero gap possible.
Read long CSV using 'screenline_id' for units, 'report_month' for periods, and 'avg_weekday_hgv' for values.
The spillover needed to erase the gap is below the largest observed rise (109.139 trucks per weekday) among donors allowed to rise, based on fit- and post-period averages.
```

When the threshold is finite, the last line compares it with the largest observed change in the needed direction among donors allowed to move that way. The observed change is each donor's post-period mean minus its fit-period mean, measured on the analysis scale.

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

Use `--log-index`, `--units`, and `--slack` at most once each. The command exits with code 2 if you repeat any of these options, list the same `--post` period twice, or set the `--log-index` base after `--fit-end`.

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

Use `--fit-cap` in place of `--slack` to limit how far the comparison can be from the observed value in each period before the policy. Keep that cap the same across runs when comparing donor pools. `--slack` adds to the error at the best fit, which can change when you change donors. The fixed-cap report lists every donor in the pool, including those with zero weight.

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

`--export-series PATH` saves the observed values and the weighted donor comparison for one best fit. Use the CSV to plot the fit. Other weights can fit just as well and give a different gap. Choose a path that does not exist yet. The `phase` column marks each period as fit, post, or unused. The `treated` column gives the observed value. Join by `period` and `treated_unit`. The `units` column shows the `--units` label, `log points` with `--log-index`, or `outcome units` by default. You can open the CSV in Excel.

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

For a `--post` run with zero prediction error, add `--include-threshold` to record the minimum spillover cap per donor that allows zero, even if it exceeds every listed cap. The export shows `0.0` if zero is already possible and `No finite cap` if the permitted donor shifts cannot reach zero.

```sh
scfrontier examples/weekly-museum-admissions.csv --treated 'Central Museum' --fit-end 2026-11-08 \
  --post 2026-11-22 2026-11-29 --decline 'Canal Gallery' --units 'visits/week' \
  --spillover-caps 0 50 100 --include-threshold --export-scenarios museum.csv
```

```text
Zero is possible at 0 of 3 spillover caps.
Wrote scenarios to museum.csv
```

In `museum.csv`, `Minimum spillover cap for zero` is `150.0` visits per week on all three rows.

## Prepare a monthly toll report

The [example panel](../examples/toll-monthly.csv) contains simulated truck counts for 10 fictional screenlines over 39 months.

Read a source with one row per screenline and month directly with [the long CSV option](#prepare-the-input-csv), or use the base R script to save a wide panel for reuse. Replace the first path with your ledger and choose a new path for the panel. [Simulated traffic ledger](../examples/toll-monthly-ledger.csv)

```sh
Rscript --vanilla examples/pivot-toll-ledger.R examples/toll-monthly-ledger.csv toll-panel.csv
```

```text
Converted 390 observations to 39 months and 10 screenlines.
Wrote panel to toll-panel.csv
```

The script reads `report_month` (or `month`), `screenline_id`, and `avg_weekday_hgv`. Use one vehicle class and check that each monthly mean represents enough valid weekdays for your report. The script keeps the original screenline IDs as column names and writes months as `YYYY-MM`. The example values are trucks per weekday. To use the converted panel in the next command, replace `examples/toll-monthly.csv` with `toll-panel.csv`.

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

To join `toll-fit.csv` back to a ledger, match `period` to the ledger month in `YYYY-MM` format and `treated_unit` to `screenline_id`. The CSV includes the outcome units.

### Plot the observed and synthetic trend

Give the fitted CSV and the actual first toll month to this base R script. It labels the screenline and units and marks when the toll started. Choose a new PNG path.

```sh
Rscript --vanilla examples/plot-toll-series.R toll-fit.csv 2026-01 toll-fit.png
```

```text
Plotted observed and synthetic traffic for NB01. Toll starts 2026-01.
Wrote plot to toll-fit.png
```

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

| Window | Spillover cap per donor | Prediction error | Lowest gap | Highest gap | Includes zero |
| --- | ---: | ---: | ---: | ---: | --- |
| 2026 Q3 | 50.0 | 0.0 | -159.3 | -20.6 | No |
| 2026 Q3 | 50.0 | 32.0 | -191.3 | 11.4 | Yes |

- `--holdout START END` checks the mean observed minus synthetic gap from START through END. It fits one set of weights on the rows before START. With only one training row, the command warns and still reports the gap. END must be on or before `--fit-end`. The scenario fit still uses all rows through `--fit-end`. With `--log-index`, use a base period before START.
- `--prediction-errors` gives one or more nonnegative amounts in the outcome units. Each amount widens the interval by that amount on both ends. Use zero as a baseline and treat the holdout gap as a guide when choosing what to test. [Prediction error method](../paper/method.md#a-separate-counterfactual-prediction-error-budget)
- `--windows` reads `quarter,post_start,post_end` and uses every panel row from start through end. Save the file as UTF-8 CSV. Exact headers take priority over unique matches that differ by case, spaces, underscores, or hyphens. Endpoints must match periods in the panel. Daily endpoints may use ISO dates, `YYYY/MM/DD`, or U.S. `MM/DD/YYYY`. With `--long-day-first`, use `YYYY-MM-DD` endpoints. For monthly data, use `YYYY-MM`. To check just one window, use `--post 2026-07 2026-08 2026-09` in place of `--windows` and its path.
- Use a `.csv` path in `--export-scenarios` for a spreadsheet-ready file with full-precision values, window dates, station and units. Choose one output path per report.

## Export scenarios and fit for several windows

The [simulated traffic panel](../examples/toll-review-panel.csv) has 83 months and 14 fictional screenlines. It reports heavy trucks per weekday and includes seasonal traffic, a drop in 2020, and a toll at BR107 starting in January 2026. The [window file](../examples/toll-review-windows.csv) covers July through September, October, and November.

```sh
scfrontier examples/toll-review-panel.csv --treated BR107 --fit-end 2025-12 \
  --windows examples/toll-review-windows.csv --fit-cap 80 --rise DV204 DV219 \
  --units "trucks per weekday" --spillover-caps 0 65 130 \
  --holdout 2025-10 2025-12 --prediction-errors 0 40 \
  --export-scenarios november-toll.md --export-series november-fit.csv
```

```text
Zero is possible in 2 of 18 scenarios.
Holdout mean gap: +17.052 trucks per weekday.
Wrote scenarios to november-toll.md
Wrote series for one best fit to november-fit.csv
```

With up to 130 extra trucks per weekday at each eligible donor and 40 trucks per weekday of prediction error, only October can include zero. These rows are from `november-toll.md`. The settings appear above the table. `Window` shows the label from the window file.

| Window | Spillover cap per donor | Prediction error | Lowest gap | Highest gap | Includes zero |
| --- | ---: | ---: | ---: | ---: | --- |
| 2026 Q3 | 130.0 | 40.0 | -349.6 | -4.3 | No |
| October 2026 | 130.0 | 40.0 | -304.3 | 46.2 | Yes |
| November 2026 | 130.0 | 40.0 | -415.2 | -71.6 | No |

Use two new paths. The fitted CSV marks a period `post` if any window covers it. Overlapping windows share the same CSV row. Earlier rows through `--fit-end` are `fit`. January through June 2026 are `unused` in this run. Join the CSV to the source by `period` and `treated_unit`. The CSV shows one best fit before spillover adjustment and includes the outcome units.

With zero prediction error, add `--include-threshold` to export the minimum spillover cap for zero separately for each window, as in this simulated transfer station report.

```sh
scfrontier examples/weekly-transfer-tonnage.csv --treated 'Pilot Transfer' --fit-end 2026-10-25 \
  --windows examples/weekly-transfer-windows.csv --rise 'Bypass Transfer' --units 'tonnes/week' \
  --spillover-caps 0 20 50 --include-threshold --export-scenarios transfer.csv
```

```text
Zero is possible in 3 of 6 scenarios.
Wrote scenarios to transfer.csv
```

In `transfer.csv`, `Minimum spillover cap for zero` is `20.0` tonnes per week for Early and `48.0` for Latest.

## Compare historical holdout gaps

Use several pre-policy windows to see how much the forecast for a monthly or quarterly average can miss. The [simulated freight ledger](../examples/freight-holdout-ledger.csv) contains 996 rows for 12 fictional screenlines. Each row has a month, station ID, vehicle class, weekday truck average, valid weekday count, units, and an extract ID. The simulated toll at TOL-041 starts in January 2026. The [holdout window file](../examples/freight-holdout-windows.csv) lists three earlier quarters.

```sh
Rscript --vanilla examples/pivot-toll-ledger.R examples/freight-holdout-ledger.csv freight-panel.csv
scfrontier freight-panel.csv --treated TOL-041 --fit-end 2025-12 \
  --holdout-windows examples/freight-holdout-windows.csv --units "trucks per weekday" \
  --export-holdouts freight-holdouts.md
```

```text
Converted 996 observations to 83 months and 12 screenlines.
Wrote panel to freight-panel.csv
Largest absolute mean gap across 3 holdout windows: 88.521 trucks per weekday.
Wrote holdout table to freight-holdouts.md
```

The report records the source files, treated screenline, donors, fit rule, and units above the table. These are the gaps in trucks per weekday.

| Window | Training ends | Holdout start | Holdout end | Mean gap | Absolute mean gap |
| --- | --- | --- | --- | ---: | ---: |
| 2024 Q3 | 2024-06 | 2024-07 | 2024-09 | -64.230 | 64.230 |
| 2025 Q3 | 2025-06 | 2025-07 | 2025-09 | +88.521 | 88.521 |
| 2025 Q4 | 2025-09 | 2025-10 | 2025-12 | -2.024 | 2.024 |

Choose the windows before looking at their gaps. The CSV needs `window,holdout_start,holdout_end`. Each window must cover the same number of panel rows, including both ends. Use `YYYY-MM` for monthly data. Daily endpoints also accept `YYYY/MM/DD` or U.S. `MM/DD/YYYY`. Set `--fit-end` to the last eligible pre-policy period. Each window gets its own best fit using all rows before its start. Use the same donor selection as in the scenario analysis. With `--log-index`, use a base period before every holdout.

Leave at least two panel rows before each holdout start to check how the fit tracks changes over time. With only one training row, the command warns and still reports the gap.

The mean gap averages observed minus synthetic values. The absolute mean gap takes the absolute value after averaging. Use the range of historical misses to choose amounts to test with `--prediction-errors` in a separate scenario run.

Choose one new output path. Use `.md` to share the settings with a reviewer or `.csv` for Excel. The CSV carries the original station and window keys, units, and full-precision gaps.

## Check California cigarette sales

The [California tobacco case](case-california-tobacco.md#run-the-check) shows the full command and output for the check with Arizona, Nevada, and Oregon. It uses annual cigarette sales from the CDC.
Another worked case checks [regional GDP in the Basque Country](case-basque-gdp.md).
See also the [Vermont power case](case-vermont-power.md) on generation after a plant shutdown.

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
| `breakdown(tolerance, ...)` | the smallest spillover limit (`radius`) that can bring the gap to zero with weights that meet the fit limit (`tolerance`). The result gives the weights and donor shifts that reach zero. If no spillover limit works, `radius`, `weights`, and `spillover` are `None`. The `status` is `wrong_direction` when the allowed shifts that can affect the gap only move it farther from zero. It is `no_exposure` when no donor allowed to shift can get positive weight within the fit limit |
| `tolerance_to_zero()` | the smallest pre-period error at which zero is attainable with no spillover, or `None` if no such fit exists |

## Explore the Vancouver study

![Smallest decline in Victoria that brings the Vancouver gap to zero, plotted against the extra pre-period fit error allowed. It falls from above 3 log points at no extra error to zero at about 0.49.](frontier.png)

The figure repeats the calculation over a range of `--slack` values. The dashed and dotted lines add a cap on how wrong the synthetic control's prediction may be.

With the fit allowance in the README example and zero prediction error, a fall of 0.956 log points in Victoria is enough to bring Vancouver's estimated effect to zero. The first line rounds the minimum required fall up. The listed shift rounds to the nearest thousandth and shows `-0.955`.

Open the [interactive study](index.html) from the repository root.

```sh
python -c \
  'import webbrowser; from pathlib import Path; page = Path("docs/index.html"); url = page.resolve().as_uri(); webbrowser.open(url)'
```

The command opens the study in a browser without printing a report. The page shows the threshold as you move the fit allowance slider.

- [STUDY.md](../STUDY.md): the Vancouver example in full, with data sources, placebo checks and a simulation.
- [paper/method.md](../paper/method.md): the method and its proof.

## Understand the limits

- The threshold assumes that after removing spillover, the weighted comparison would exactly match what would have happened in the treated place without the policy. Use `--prediction-errors` when exporting a scenario table to allow for error in that prediction.
- Each run checks one treated unit. Use `--windows` to check several post-treatment summaries with the same fit settings.
- Choose which donors can move based on knowledge of the setting before looking at the answer.
- By default, all unit columns other than the treated unit are used as donors. Weights are non-negative and sum to one. Fit is measured by the largest absolute pre-period error.
