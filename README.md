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

After installing, run the guide examples from the repository root. Add options to a `scfrontier` command with a CSV path, `--treated`, `--fit-end`, and `--post`.

| Task | Options or action | Guide |
| --- | --- | --- |
| Pick the treated unit and periods | `--treated`, `--fit-end`, `--post` | [Pick periods](docs/usage.md#pick-the-treated-unit-and-periods) |
| Put the data on a log scale | `--log-index 2012-01` | [Use a log scale](docs/usage.md#choose-a-scale-fit-allowance-and-spillover-directions) |
| Allow more pre-period error | `--slack 0.1` | [Allow more error](docs/usage.md#choose-a-scale-fit-allowance-and-spillover-directions) |
| Set which donors may go down or up | `--decline Victoria` or `--rise Victoria` | [Set directions](docs/usage.md#choose-a-scale-fit-allowance-and-spillover-directions) |
| Choose or drop comparison units | `--donors "Harbor East,Hillcrest,Pine Junction"` or `--exclude "Harbor East"` | [Choose donors](docs/usage.md#compare-donor-pools-at-a-fixed-fit-cap) |
| Compare pools under the same fit cap | `--fit-cap 9` | [Compare pools](docs/usage.md#compare-donor-pools-at-a-fixed-fit-cap) |
| List all donors, including those with zero weight | `--details` | [Read the fit report](docs/usage.md#compare-donor-pools-at-a-fixed-fit-cap) |
| Save and read the fitted series | `--export-series series.csv`, then `cat series.csv` | [Export a CSV](docs/usage.md#export-the-fitted-series) |
| Save gap ranges for several spillover caps | `--spillover-caps 0 150 250 --export-scenarios scenarios.csv` | [Export a scenario table](docs/usage.md#export-a-spillover-scenario-table) |
| Check spillover in public cigarette sales data | `--rise Arizona Nevada Oregon`, `--units "packs per person"` | [California tobacco case](docs/case-california-tobacco.md) |
| Run the analysis from Python | `python` | [Use Python](docs/usage.md#run-the-analysis-from-python) |
| Explore the Vancouver example with a slider | Open `docs/index.html` | [Explore the study](docs/usage.md#explore-the-vancouver-study) |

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
