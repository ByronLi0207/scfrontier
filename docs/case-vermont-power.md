# Could replacement generation erase Vermont's power gap?

A grid planner sees Vermont's generation drop after Vermont Yankee shuts down on December 29, 2014. How much would the closure have to boost generation in other states to erase the estimated gap? [Shutdown and replacement options](https://www.eia.gov/Todayinenergy/detail.php?id=19811)

The U.S. Energy Information Administration reports annual net generation in megawatt-hours by state. Use the October 11, 2026 archived copy of the 1990–2025 workbook from [Historical State Data](https://www.eia.gov/electricity/data/state/) (about 2.7 MB, [public domain](https://www.eia.gov/about/copyrights_reuse.php)).

## Prepare the panel

Work in a fresh directory. If you [installed scfrontier with pip](../README.md#install), keep that virtual environment active. If you use `uvx`, create and activate a virtual environment for the workbook tools first.

```sh
uv venv --seed --python 3.13
. .venv/bin/activate
```

Download the workbook and keep the total across all producers and fuels, with one column per state.

```sh
curl -fsSLo annual_generation_state.xlsx \
  https://web.archive.org/web/20261011120502id_/https://www.eia.gov/electricity/data/state/annual_generation_state.xlsx
python -m pip install openpyxl
python -W 'ignore:Cannot parse header or footer:UserWarning' - <<'PY' > vermont-power.csv
import csv, sys
from openpyxl import load_workbook
states = "CT DE MA MD ME NH NJ NY PA RI VT".split()
sheet = load_workbook("annual_generation_state.xlsx", read_only=True, data_only=True).worksheets[0]
rows = sheet.iter_rows(min_row=3, max_col=5, values_only=True)
totals = {(y, s): mwh for y, s, p, f, mwh in rows if p == "Total Electric Power Industry" and f == "Total"}
writer = csv.writer(sys.stdout)
writer.writerow(["year", *states])
writer.writerows([y, *(totals[y, s] for s in states)] for y in range(2001, 2017))
PY
```

## Run the check

Fit through 2012, before the [2013 closure announcement](https://www.eia.gov/TODAYinENERGY/detail.php?id=12851). Average the first two full years after shutdown.
Compare each state with its own 2001 level. Allow five extra log points of fit error beyond the best fit. Allow generation gains only in the other New England states and New York.

If you use `uvx`, take the [installation command](../README.md#install) and replace `--help` with the arguments after `scfrontier` below.

```sh
scfrontier vermont-power.csv --treated VT --fit-end 2012 --post 2015 2016 \
  --log-index 2001 --slack 5 --rise CT MA ME NH NY RI
```

```text
Allowing spillover of up to 99.436 log points per donor makes a zero gap possible.
Pre-period fit cap: 18.257
Donors allowed to decline: none
Donors allowed to rise: CT, MA, ME, NH, NY, RI
This uses the allowed spillover directions and assumes the corrected comparison predicts the untreated outcome without error.
To check the fit, rerun with --export-series series.csv and open series.csv.

Treated unit: VT, 10 donors
Fit periods: 2001 to 2012 (12)
Post-period outcome: mean of 2015, 2016
Values are 100 x log(value / value in 2001)
Without spillover, the gap ranges from -129.037 to -99.435

Best fit, largest pre-period error: 13.257
Gap at one best fit (treated minus synthetic): -113.965
Weights: PA 0.447, NH 0.332, RI 0.220
Weights at the threshold: NH 0.537, ME 0.324, RI 0.140
Donor shifts at the threshold (approximate): ME 99.435, NH 99.435, RI 99.435
```

Vermont falls below every comparison that meets the fit cap before spillover is removed.
The first line rounds the minimum spillover up so the displayed cap is large enough to reach zero. The donor shifts round to the nearest thousandth.
One way to reach zero would require Maine, New Hampshire, and Rhode Island to generate about 2.7 times their respective no-shutdown levels, using the geometric mean over both years.
The check assumes the corrected comparison predicts Vermont's output without the shutdown. State totals cannot show where the replacement power came from or how much demand changed.
