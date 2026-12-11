# scfrontier

If you use synthetic control to evaluate a policy in one place, scfrontier checks how much the policy would have to affect the comparison places for the estimated effect to be zero. It lets the comparison weights vary within the pre-treatment fit error you allow.

Synthetic control uses a weighted mix of comparison places, called donors, to estimate what would have happened without the policy. Spillover is the policy's effect on those comparison places.

[Open the spillover demo](https://byronli0207.github.io/scfrontier/).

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

If you have [uv](https://docs.astral.sh/uv/), you can run the command without a separate install. uv picks a suitable Python.

```sh
uvx --from git+https://github.com/ByronLi0207/scfrontier scfrontier --help
```

## Check how much spillover would erase the gap

This example uses monthly new-home price indexes to study Vancouver's 2016 foreign-buyer tax, fitting through June before the July announcement and testing spillover in Victoria, the only British Columbia donor. See the [study](STUDY.md) and the [monthly indexes for 21 Canadian markets](data/panel.csv).

```sh
scfrontier data/panel.csv --treated Vancouver --fit-end 2016-06 \
  --post 2016-08 2016-09 --log-index 2012-01 --slack 0.1 --decline Victoria
```

```text
Allowing spillover of up to 0.956 log points per donor makes a zero gap possible.
Pre-period fit cap: 2.030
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

See the [Vancouver study guide](docs/usage.md#explore-the-vancouver-study) for how to read the threshold.

## More commands

Run these commands from the root of the cloned repository after installing scfrontier.

| Task | Command |
| --- | --- |
| [Pick periods](docs/usage.md#pick-the-treated-unit-and-periods) | `scfrontier examples/toll-monthly.csv --treated NB01 --fit-end 2025-12 --post 2026-01` |
| [Allow more fit error](docs/usage.md#allow-more-pre-period-error) | `scfrontier data/panel.csv --treated Vancouver --fit-end 2016-06 --post 2016-08 --slack 0.1` |
| [Set a fit cap](docs/usage.md#compare-donor-pools-at-a-fixed-fit-cap) | `scfrontier data/panel.csv --treated Vancouver --fit-end 2016-06 --post 2016-08 --fit-cap 2` |
| [California tobacco case](docs/case-california-tobacco.md#run-a-quick-check) | `scfrontier examples/california-tobacco.csv --treated California --fit-end 1988 --post 1990` |

See how to [prepare a monthly toll report](docs/usage.md#prepare-a-monthly-toll-report) with a scenario table and fitted series, [check prediction error across quarters](docs/usage.md#check-prediction-error-across-quarters), [export scenarios and fit for several windows](docs/usage.md#export-scenarios-and-fit-for-several-windows), or [compare historical holdout gaps](docs/usage.md#compare-historical-holdout-gaps).

The [usage guide](docs/usage.md) gives full commands and example output.

## Input

See how to [prepare the input CSV](docs/usage.md#prepare-the-input-csv).

## Limits

See the [assumptions and fit limits](docs/usage.md#understand-the-limits).

## Tests

Run `uv run --locked python -m pytest -q` from the repository root.

The code is MIT licensed. The housing data are from Statistics Canada, New Housing Price Index (2007=100), table 18-10-0052-01. See the [data notes](data/README.md) and the [Statistics Canada Open Licence](https://www.statcan.gc.ca/en/terms-conditions/open-licence).

Developed with AI coding assistants under the author's direction.
