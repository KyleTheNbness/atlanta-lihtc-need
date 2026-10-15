"""Download and classify City of Atlanta building permits (2019-2024).

Source: City of Atlanta DPCD, "All Building Permits 2019-2024" (Accela export).
ArcGIS item 655f985f43cc40b4bf2ab7bc73d2169b. Public but unlisted on the hub.

Usage (from repo root):
    python src/ingest/permits.py
"""
import re
import sys
import urllib.request
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import DATA_RAW, DATA_PROCESSED  # noqa: E402

URL = ("https://www.arcgis.com/sharing/rest/content/items/"
       "655f985f43cc40b4bf2ab7bc73d2169b/data")
RAW = DATA_RAW / "BuildingPermits2019_2024.csv"

MULTI_UNIT_WORDS = re.compile(r"DUPLEX|TRIPLEX|QUAD|FOURPLEX|APART|MULTI|UNITS", re.I)
NON_RESIDENTIAL_WORDS = re.compile(r"COMMERCIAL|PARKING DECK|WAREHOUSE|OFFICE|RETAIL|GAS STATION", re.I)
MAJOR_REHAB_WORDS = re.compile(r"RENOVAT|REHAB|GUT|ALL UNITS|REMODEL|UPGRADE|IN-KIND", re.I)
BUILDING_WORDS = re.compile(r"UNITS?|BUILDING|BLDG|APART|COMPLEX", re.I)
MINOR_WORDS = re.compile(r"LEASING OFFICE|FITNESS|CLUBHOUSE|AMENITY|POOL|CONDO|RESTROOM", re.I)
UNIT_COUNT = re.compile(r"(\d+)[\s-]*(?:UNIT|APT|APARTMENT)", re.I)


def download(force: bool = False) -> Path:
    if RAW.exists() and not force:
        return RAW
    RAW.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(URL, RAW)
    return RAW


def classify(df: pd.DataFrame) -> pd.DataFrame:
    """Add event_type: mf_demolition / small_mf_demolition / mf_major_rehab / mf_new / other."""
    t = df["RECORD TYPE"].fillna("")
    d = df["DESCRIPTION"].fillna("")

    mf_demo = (t == "Multi Family Demolition") & ~d.str.contains(NON_RESIDENTIAL_WORDS)
    small_mf_demo = (t == "Residential Demolition") & d.str.contains(MULTI_UNIT_WORDS)
    mf_rehab = ((t == "Multi Family Alteration")
                & d.str.contains(MAJOR_REHAB_WORDS)
                & d.str.contains(BUILDING_WORDS)
                & ~d.str.contains(MINOR_WORDS))
    mf_new = t == "Multi Family New"

    df = df.copy()
    df["event_type"] = "other"
    df.loc[mf_new, "event_type"] = "mf_new"
    df.loc[mf_rehab, "event_type"] = "mf_major_rehab"
    df.loc[small_mf_demo, "event_type"] = "small_mf_demolition"
    df.loc[mf_demo, "event_type"] = "mf_demolition"
    df["units_in_text"] = d.str.extract(UNIT_COUNT)[0].astype(float)
    df["year"] = pd.to_datetime(df["DATE OPENED"], errors="coerce").dt.year
    return df


def main() -> None:
    df = pd.read_csv(download(), dtype=str)
    df = classify(df)
    out = DATA_PROCESSED / "permits_classified.csv"
    df.to_csv(out, index=False)
    print(f"{len(df):,} permits -> {out}")
    print(pd.crosstab(df["event_type"], df["year"]))


if __name__ == "__main__":
    main()
