# Could cross-border cigarette sales erase California's gap?

A tobacco policy analyst wants to know how much California's Proposition 99 would have to raise sales in neighboring states to explain away California's lower sales. The [tax began on January 1, 1989](https://cdtfa.ca.gov/lawguides/vol3/ctptl/ctptl-ch2-all.html#30121).

The CDC's [The Tax Burden on Tobacco, 1970–2019](https://chronicdata.cdc.gov/d/7nwe-3aj9) reports annual tax-paid cigarette packs sold per person. The data are available under the [Open Data Commons Attribution License 1.0](https://opendatacommons.org/licenses/by/1-0/). The extract was downloaded on 2026-12-10.

## Prepare the panel

After [installing scfrontier](../README.md#install), use the [prepared CSV](../examples/california-tobacco.csv) or build it in a fresh directory with `curl` and base R. The download has one row per state and year. Keep the states and put each one in its own column.

```sh
curl -fsSG https://chronicdata.cdc.gov/resource/7nwe-3aj9.csv \
  --data-urlencode '$select=year,locationabbr,locationdesc,data_value,data_value_unit' \
  --data-urlencode "\$where=submeasureid='453CGS' AND year between '1970' and '1991'" \
  --data-urlencode '$order=year,locationabbr' --data-urlencode '$limit=1500' -o tobacco-source.csv
Rscript -e 'd <- read.csv("tobacco-source.csv")
d <- d[d$locationabbr != "DC", c("year", "locationdesc", "data_value")]
panel <- reshape(d, idvar="year", timevar="locationdesc", direction="wide")
names(panel) <- sub("^data_value[.]", "", names(panel))
write.csv(panel, "california-tobacco.csv", row.names=FALSE, quote=FALSE)'
```

## Run a quick check

From the repository root, use the included panel to check 1990 with the best fit error as the cap. By default, all donors can move in either direction.

```sh
scfrontier examples/california-tobacco.csv --treated California --fit-end 1988 --post 1990
```

The first line gives the spillover threshold.

```text
Allowing spillover of up to 8.341 outcome units per donor makes a zero gap possible.
```

The [full check](#run-the-check) averages 1990 and 1991 and allows only gains in the three neighboring states.

## Run the check

From the repository root, use the included `examples/california-tobacco.csv`. If you built the panel in a fresh directory, use `california-tobacco.csv` as the input path. Fit through 1988 and allow one extra pack per person of fit error. Use the mean of fiscal years 1990 and 1991. Fiscal year 1989 straddles the tax start. Keep the other states as comparisons and allow sales to rise only in Arizona, Nevada, and Oregon, where buyers could cross the state line. [Fiscal-year table](https://www.ncdor.gov/documents/reports/table9-7/open) · [Spillover study](https://arxiv.org/abs/1902.07343)

```sh
scfrontier examples/california-tobacco.csv --treated California --fit-end 1988 \
  --post 1990 1991 --slack 1 --rise Arizona Nevada Oregon \
  --units "packs per person" --export-series california-fit.csv
```

```text
Allowing spillover of up to 16.005 packs per person per donor makes a zero gap possible.
Pre-period fit cap: 2.2300035170387256
Donors allowed to decline: none
Donors allowed to rise: Arizona, Nevada, Oregon
This uses the allowed spillover directions and assumes the corrected comparison predicts the untreated outcome without error.
Wrote series for one best fit to california-fit.csv

Treated unit: California, 49 donors
Fit periods: 1970 to 1988 (19)
Post-period outcome: mean of 1990, 1991
Values are in packs per person.
Without spillover, the gap ranges from -15.388 to -6.971

Best fit, largest pre-period error: 1.230
Gap at one best fit (treated minus synthetic): -11.883
Weights: Oregon 0.373, Utah 0.181, Massachusetts 0.160, Hawaii 0.127, Arizona 0.056, Alaska 0.053, Nevada 0.030, Colorado 0.020
Weights at the threshold: Oregon 0.323, Arizona 0.241, Hawaii 0.180, Utah 0.149, Connecticut 0.053, New Hampshire 0.034, Alaska 0.020
Donor shifts at the threshold (approximate): Arizona 16.005, Oregon 16.005
```

California's sales were lower than every fitted comparison within the chosen cap before any spillover correction. The threshold is a per-state cap. The weights at that threshold give one way for Arizona and Oregon sales increases to erase the gap. Open `california-fit.csv` to see the observed and fitted series at one best fit.

The calculation assumes that the corrected comparison predicts California's untreated sales. It cannot measure actual spillover, rule out policy changes in other states, or tell where California residents bought or smoked cigarettes.
