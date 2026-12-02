"""Extract the archived Statistics Canada new housing price index panel."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import io
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_URL = "https://www150.statcan.gc.ca/n1/tbl/csv/18100052-eng.zip"
ARCHIVE_SHA256 = "0a8b2e4cb148b8f82900448788c85cf67c82ea84a64e4332408e62d352259d81"
PANEL_SHA256 = "3013170c7d373861658f81ff6937b4f112b3b7d6fc0fce17598b3c82315e6b1f"
COMBINED_GEOGRAPHIES = {"13310, 13320, 13305", "35535, 35532", "35580, 35595"}


def extract_panel(archive: bytes) -> bytes:
    """Return the balanced January 2012–September 2016 metro panel as CSV."""
    series: dict[str, dict[str, str]] = {}
    with ZipFile(io.BytesIO(archive)) as zipped:
        with zipped.open("18100052.csv") as raw:
            rows = csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig"))
            for row in rows:
                geography = row["DGUID"]
                metro = geography.startswith(("2011S0503", "2011S0504"))
                month = row["REF_DATE"]
                if not (
                    (metro or geography in COMBINED_GEOGRAPHIES)
                    and "2012-01" <= month <= "2016-09"
                    and row["New housing price indexes"] == "Total (house and land)"
                    and row["VALUE"]
                ):
                    continue
                market = row["GEO"].rsplit(", ", 1)[0]
                market_values = series.setdefault(market, {})
                if month in market_values:
                    raise ValueError(f"Duplicate observation for {market} in {month}")
                if float(row["VALUE"]) <= 0:
                    raise ValueError(f"Nonpositive index for {market} in {month}")
                market_values[month] = row["VALUE"]

    months = sorted(series["Vancouver"])
    cities = sorted(market for market, values in series.items() if sorted(values) == months)
    if len(months) != 57 or len(cities) != 21 or "Victoria" not in cities:
        raise ValueError("The balanced archival panel differs from its expected dimensions")

    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["month", *cities])
    writer.writerows([month, *(series[city][month] for city in cities)] for month in months)
    return output.getvalue().encode("utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Use a local copy of the official ZIP")
    parser.add_argument("--output", type=Path, default=ROOT / "data/panel.csv")
    args = parser.parse_args()
    if args.archive is None:
        request = Request(ARCHIVE_URL, headers={
            "Accept": "application/zip",
            "User-Agent": "scfrontier/0.1.0 (public table reproduction)",
        })
        with urlopen(request, timeout=60) as response:
            archive = response.read()
    else:
        archive = args.archive.read_bytes()
    archive_digest = sha256(archive).hexdigest()
    if archive_digest != ARCHIVE_SHA256:
        raise ValueError(f"Unexpected archival ZIP SHA-256: {archive_digest}")

    panel = extract_panel(archive)
    panel_digest = sha256(panel).hexdigest()
    if panel_digest != PANEL_SHA256:
        raise ValueError(f"Unexpected extracted panel SHA-256: {panel_digest}")
    args.output.write_bytes(panel)
    print(f"Source ZIP SHA-256: {archive_digest}")
    print(f"Panel SHA-256: {panel_digest}")
    print("Extracted 57 months × 21 markets from Statistics Canada table 18-10-0052-01.")


if __name__ == "__main__":
    main()
