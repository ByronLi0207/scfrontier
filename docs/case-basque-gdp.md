# Could firms moving next door erase the Basque Country's GDP gap?

A regional economist finds that Basque GDP per person fell behind a synthetic control after the conflict began around 1970.
A critic says firms moved to the neighboring regions and raised their GDP. How large would that move have to be to erase the gap?

The data are real GDP per person for 17 Spanish regions, 1955 to 1997, from Abadie and Gardeazabal (2003, American Economic Review 93(1)). They ship as the `basque` dataset in the CRAN package [Synth](https://cran.r-project.org/package=Synth) (version 1.1-10, GPL-2 or later), downloaded on 2026-12-11.

The panel is not bundled. To build it in a fresh directory, download the package source (about 80 KB) and reshape it with base R. The script drops the all-Spain average, shortens region names, and converts thousands of 1986 US dollars to dollars.

```sh
curl -fsSO https://cran.r-project.org/src/contrib/Synth_1.1-10.tar.gz
tar xzf Synth_1.1-10.tar.gz Synth/data/basque.RData
Rscript -e 'load("Synth/data/basque.RData")
d <- basque[basque$regionno != 1, c("year", "regionname", "gdpcap")]; d$gdpcap <- round(1000 * d$gdpcap)
d$regionname <- sub(" [(].*", "", d$regionname)
panel <- reshape(d, idvar = "year", timevar = "regionname", direction = "wide")
names(panel) <- sub("^gdpcap[.]", "", names(panel)); write.csv(panel, "basque-gdp.csv", row.names = FALSE, quote = FALSE)'
```

## Run the check

Fit through 1969 and average 1990 to 1997. Allow 50 dollars of extra fit error, about a third more than the best fit. Let only the three neighbors, Cantabria, Navarra and La Rioja, be pushed up.

```sh
scfrontier basque-gdp.csv --treated "Basque Country" --fit-end 1969 \
  --post 1990 1991 1992 1993 1994 1995 1996 1997 --units "1986 dollars per person" \
  --slack 50 --rise Cantabria Navarra Rioja
```

```text
Allowing spillover of up to 1053.282 1986 dollars per person per donor makes a zero gap possible.
Pre-period fit cap: 183.221
Donors allowed to decline: none
Donors allowed to rise: Cantabria, Navarra, Rioja
This uses the allowed spillover directions and assumes the corrected comparison predicts the untreated outcome without error.
To check the fit, rerun with --export-series series.csv and open series.csv.

Treated unit: Basque Country, 16 donors
Fit periods: 1955 to 1969 (15)
Post-period outcome: mean of 1990, 1991, 1992, 1993, 1994, 1995, 1996, 1997
Values are in 1986 dollars per person.
Without spillover, the gap ranges from -1462.152 to -132.378

Best fit, largest pre-period error: 133.221
Gap at one best fit (treated minus synthetic): -689.725
Weights: Madrid 0.512, Baleares 0.217, Principado De Asturias 0.144, Navarra 0.126
Weights at the threshold: Madrid 0.559, Cantabria 0.305, Baleares 0.136
Donor shifts at the threshold (approximate): Cantabria 1053.281
```

## How to read it

Every fit within the cap puts the Basque Country below its synthetic control, by 132 to 1,462 dollars.
To reach a zero gap, a neighbor would need about 1,053 dollars per person of extra GDP from the conflict. That is about 14% of Cantabria's 1990–1997 mean of 7,663 dollars.

Independent check: a minimax linear program in Python (SciPy `linprog`) on the same panel gives a best-fit largest error of 133.221, the same four weights, and a gap of -689.725.

## What the tool cannot answer here

It cannot measure how much activity moved, and it assumes the corrected comparison predicts untreated Basque GDP without error. Other events from 1970 to 1997, such as Spain's transition to democracy and its entry into the European Community, also affected every region.
