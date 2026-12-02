# New Housing Price Index panel

`panel.csv` contains monthly observations of the archived New Housing Price Index (2007=100), “Total (house and land),” from January 2012 through September 2016. The index tracks constant-quality builders’ prices of new single-detached, semi-detached and row homes. Retain all complete metropolitan and census agglomeration series, including the three historically combined series, and omit national, regional and provincial aggregates. The panel has one Vancouver column and 20 comparison-market columns. Values are original published index numbers. [Statistics Canada table 18-10-0052-01](https://doi.org/10.25318/1810005201-eng) · [Statistics Canada index guide](https://www150.statcan.gc.ca/n1/pub/62f0014m/62f0014m2022003-eng.htm)

From the repository root, run `uv run --locked python scripts/fetch_data.py` to download and verify the [original ZIP archive](https://www150.statcan.gc.ca/n1/tbl/csv/18100052-eng.zip) and rebuild the panel. The downloader accepts a local copy via `--archive` and leaves the ZIP outside the repository. The model can run offline against the frozen CSV.

| Artifact | SHA-256 |
|---|---|
| Original ZIP | `0a8b2e4cb148b8f82900448788c85cf67c82ea84a64e4332408e62d352259d81` |
| `panel.csv` | `3013170c7d373861658f81ff6937b4f112b3b7d6fc0fce17598b3c82315e6b1f` |

The primary model takes 100 times each market’s natural log index change since January 2012. Fit uses January 2012–June 2016. The tax was announced on July 25, 2016 and came into effect in Metro Vancouver on August 2, 2016. The analysis skips July and averages August and September, ending before the October mortgage insurance eligibility changes. The sensitivity runs also use the published 2007-base series and a January 2013 rebase on the same fit and outcome months. [British Columbia announcement](https://news.gov.bc.ca/releases/2016PREM0080-001346) · [October mortgage rules](https://www.canada.ca/en/department-finance/news/2016/10/technical-backgrounder-mortgage-insurance-rules-income-proposals-revised-october-14-2016.html)

Source: Statistics Canada, New housing price index (2007=100), table 18-10-0052-01, January 2012 to September 2016. Reproduced and distributed on an "as is" basis with the permission of Statistics Canada.

Adapted from Statistics Canada, New housing price index (2007=100), table 18-10-0052-01, January 2012 to September 2016. This does not constitute an endorsement by Statistics Canada of this product. [Statistics Canada Open Licence](https://www.statcan.gc.ca/en/terms-conditions/open-licence)
