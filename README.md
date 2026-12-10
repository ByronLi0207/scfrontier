# scfrontier

If you use synthetic control to evaluate a policy in one place, scfrontier checks how much the policy would have to affect the comparison places for the estimated effect to be zero. It lets the comparison weights vary within the pre-treatment fit error you allow.

![Smallest decline in Victoria that brings the Vancouver gap to zero, plotted against the extra pre-period fit error allowed. It falls from above 3 log points at no extra error to zero at about 0.49.](docs/frontier.png)

## Install

Use Git and Python 3.11 to 3.13. For example, on macOS or Linux with Python 3.13:

```sh
git clone https://github.com/ByronLi0207/scfrontier
cd scfrontier
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install .
```

## Check how much spillover would erase the gap

This example uses monthly new-home price indexes to study Vancouver's 2016 foreign-buyer tax, fitting through June before the July announcement and testing spillover in Victoria, the only British Columbia donor. [Study](STUDY.md) · [Monthly indexes for 21 Canadian markets](data/panel.csv)

```sh
scfrontier data/panel.csv --treated Vancouver --fit-end 2016-06 \
  --post 2016-08 2016-09 --log-index 2012-01 --slack 0.1 --decline Victoria
```

```text
Allowing spillover of up to 0.956 log points per donor makes a zero gap possible.
Pre-period fit cap: 2.029956019605506
Donors allowed to decline: Victoria
Donors allowed to rise: none
This uses the allowed spillover directions and assumes the corrected comparison predicts the untreated outcome without error.
To check the fit, rerun with --export-series series.csv and open series.csv.

Treated unit: Vancouver, 20 donors
Fit periods: 2012-01 to 2016-06 (54)
Post-period outcome: mean of 2016-08, 2016-09
Values are 100 x log(value / value in 2012-01)
Without spillover, the gap ranges from +0.733 to +2.040

Best fit, largest pre-period error: 1.930
Gap at one best fit (treated minus synthetic): +1.766
Weights: Victoria 0.550, Charlottetown 0.278, Toronto and Oshawa 0.172
Weights at the threshold: Victoria 0.767, Toronto and Oshawa 0.233
Donor shifts at the threshold (approximate): Victoria -0.955
```

With the chosen fit allowance and zero counterfactual prediction error, allowing Victoria's index to fall by up to 0.956 log points makes a zero effect in Vancouver possible. The displayed cap is rounded up. The example weights and shift use the smaller, unrounded threshold.

## More commands

Run these commands from the repository root after installing. Use new paths for the export files.

| Task | Command | Guide |
| --- | --- | --- |
| Pick the treated unit and periods | `scfrontier examples/transit-ridership.csv --treated Harbor --fit-end 2025-02 --post 2025-04 2025-06` | [Pick periods](docs/usage.md#pick-the-treated-unit-and-periods) |
| Use a log scale | `scfrontier data/panel.csv --treated Vancouver --fit-end 2016-06 --post 2016-08 2016-09 --log-index 2012-01` | [Set the scale](docs/usage.md#choose-a-scale-fit-allowance-and-spillover-directions) |
| Allow more pre-period error | `scfrontier data/panel.csv --treated Vancouver --fit-end 2016-06 --post 2016-08 2016-09 --log-index 2012-01 --slack 0.1` | [Allow more error](docs/usage.md#choose-a-scale-fit-allowance-and-spillover-directions) |
| Set spillover directions | `scfrontier data/panel.csv --treated Vancouver --fit-end 2016-06 --post 2016-08 2016-09 --log-index 2012-01 --decline Victoria` | [Set directions](docs/usage.md#choose-a-scale-fit-allowance-and-spillover-directions) |
| Choose or drop donors | `scfrontier examples/monthly-ridership.csv --treated Harbor --fit-end 2025-04 --post 2025-05 2025-06 --donors "Harbor East,Hillcrest,Pine Junction" --exclude "Harbor East"` | [Choose donors](docs/usage.md#compare-donor-pools-at-a-fixed-fit-cap) |
| Set a common fit cap | `scfrontier examples/monthly-ridership.csv --treated Harbor --fit-end 2025-04 --post 2025-05 2025-06 --fit-cap 9` | [Compare pools](docs/usage.md#compare-donor-pools-at-a-fixed-fit-cap) |
| List every donor | `scfrontier examples/monthly-ridership.csv --treated Harbor --fit-end 2025-04 --post 2025-05 2025-06 --details` | [Read the fit report](docs/usage.md#compare-donor-pools-at-a-fixed-fit-cap) |
| Save and read the fitted series | `scfrontier examples/transit-ridership.csv --treated Harbor --fit-end 2025-02 --post 2025-04 2025-06 --decline "South Line" --export-series series.csv && cat series.csv` | [Export a CSV](docs/usage.md#export-the-fitted-series) |
| Compare spillover caps | `scfrontier examples/bridge-scenarios.csv --treated NorthBridge --fit-end 2024-12 --post 2025-01 2025-02 2025-03 --fit-cap 50 --rise EastFree WestFree --units "trucks per weekday" --spillover-caps 0 150 250 --export-scenarios scenarios.md` | [Export a scenario table](docs/usage.md#export-a-spillover-scenario-table) |
| Prepare a monthly truck traffic report | `scfrontier examples/toll-monthly.csv --treated NB01 --fit-end 2025-12 --post 2026-01 2026-02 2026-03 --fit-cap 60 --rise EB02 WB03 --units "trucks per weekday" --spillover-caps 0 100 200 400 --export-scenarios toll-2026q1.md` | [Prepare a monthly toll report](docs/usage.md#prepare-a-monthly-toll-report) |
| Check California cigarette sales | `scfrontier examples/california-tobacco.csv --treated California --fit-end 1988 --post 1990 1991 --slack 1 --rise Arizona Nevada Oregon --units "packs per person" --export-series california-fit.csv` | [California tobacco case](docs/case-california-tobacco.md) |
| Fit from Python | `python -c 'from scfrontier import SyntheticControl; model = SyntheticControl([0.5], [[1, 0]], 0.7, [0, 1]); print(model.fit())'` | [Use Python](docs/usage.md#run-the-analysis-from-python) |
| Explore the Vancouver example | `python -c 'import webbrowser; from pathlib import Path; page = Path("docs/index.html"); url = page.resolve().as_uri(); webbrowser.open(url)'` | [Explore the study](docs/usage.md#explore-the-vancouver-study) |

## Input

- Use a UTF-8 CSV with a header, unique period labels in the first column, and one numeric column per unit.
- Put rows in time order. The CLI checks this when all labels use ISO months (`YYYY-MM`) or all use ISO dates (`YYYY-MM-DD`).
- Resolve missing values. Use a dot for decimals, and quote thousands groups like `"1,200"`.
- Use donor selection to skip metadata columns.

## Limits

- The threshold depends on the allowed fit error, the spillover directions, and the assumption that the spillover-corrected comparison predicts the untreated outcome exactly.
- One treated unit and one post-treatment summary. Run it again for other periods.
- The result depends on which donors are allowed to move, so choose them from knowledge of the setting before looking at the answer.
- Problems with many donors are solved by linear programming and checked in exact arithmetic where that is feasible.
- By default, all unit columns other than the treated unit are used as donors. Weights are non-negative and sum to one. Fit is measured by the largest absolute pre-period error.

## Tests

Run `uv run --locked python -m pytest -q` from the repository root.

The code is MIT licensed. The housing data are from Statistics Canada, New Housing Price Index (2007=100), table 18-10-0052-01. See the [data notes](data/README.md) and the [Statistics Canada Open Licence](https://www.statcan.gc.ca/en/terms-conditions/open-licence).

Developed with AI coding assistants under the author's direction.
