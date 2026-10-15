"""Download Fulton County annual tax parcel snapshots (2015-2025) for City of Atlanta
multi-unit parcels (LivUnits >= 2), with a centroid for each parcel.

Source: Fulton County GIS, ArcGIS Online feature services "Tax Parcels <YEAR>".
City of Atlanta = TaxDist starting with "05".

Usage (from repo root):
    python src/ingest/parcels.py            # all years
    python src/ingest/parcels.py 2019 2024  # selected years
"""
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import DATA_RAW  # noqa: E402

BASE = "https://services1.arcgis.com/AQDHTHDrZzfsFsB5/arcgis/rest/services/"
SERVICES = {
    2015: "Tax_Parcels2015", 2016: "Tax_Parcels2016", 2017: "Tax_Parcels2017",
    2018: "Tax_Parcels2018", 2019: "Tax_Parcels2019", 2020: "Tax_Parcels2020",
    2021: "Tax_Parcels2021", 2022: "2022", 2023: "Tax_Parcels_2023",
    2024: "Tax_Parcels_2024", 2025: "Tax_Parcels_2025",
}
FIELDS = ["ParcelID", "TaxYear", "Address", "Owner", "OwnerAddr1", "OwnerAddr2", "TaxDist",
          "LandAppr", "ImprAppr", "TotAppr", "LUCode", "ClassCode", "ExCode", "LivUnits",
          "LandAcres", "NbrHood"]
WHERE_MULTI = "TaxDist LIKE '05%' AND LivUnits >= 2"
OUT_DIR = DATA_RAW / "parcels"


def query(service: str, params: dict) -> dict:
    url = f"{BASE}{service}/FeatureServer/0/query"
    body = urllib.parse.urlencode({**params, "f": "json"}).encode()  # POST: long IN (...) lists
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, data=body, timeout=60) as r:
                data = json.load(r)
            if "error" in data:
                raise RuntimeError(data["error"])
            return data
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2 * (attempt + 1))


def centroid(geom: dict | None):
    if not geom or not geom.get("rings"):
        return None, None
    ring = max(geom["rings"], key=len)
    xs, ys = zip(*ring)
    return sum(ys) / len(ys), sum(xs) / len(xs)  # lat, lon (vertex mean; fine for small parcels)


def fetch(service: str, where: str, with_geom: bool = True, page: int = 1000) -> pd.DataFrame:
    rows, offset = [], 0
    while True:
        data = query(service, {
            "where": where, "outFields": ",".join(FIELDS), "returnGeometry": str(with_geom).lower(),
            "outSR": 4326, "geometryPrecision": 6, "resultOffset": offset,
            "resultRecordCount": page, "orderByFields": "OBJECTID",
        })
        feats = data.get("features", [])
        for f in feats:
            a = f["attributes"]
            if with_geom:
                a["lat"], a["lon"] = centroid(f.get("geometry"))
            rows.append(a)
        if len(feats) < page and not data.get("exceededTransferLimit"):
            break
        offset += len(feats)
    df = pd.DataFrame(rows)
    if not df.empty:
        df["ParcelID"] = df["ParcelID"].str.strip()
        df["Owner"] = df["Owner"].str.strip()
    return df


def download_year(year: int) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"atl_multi_{year}.csv.gz"
    df = fetch(SERVICES[year], WHERE_MULTI)
    df["snapshot_year"] = year
    df.to_csv(out, index=False)
    print(f"{year}: {len(df):,} parcels, {int(df['LivUnits'].sum()):,} units -> {out.name}")
    return out


def lookup_ids(year: int, parcel_ids: list[str]) -> pd.DataFrame:
    """Fetch specific parcels (any unit count) from one year's snapshot."""
    parts = []
    for i in range(0, len(parcel_ids), 80):
        chunk = parcel_ids[i:i + 80]
        ids = ",".join("'" + p.replace("'", "''") + "'" for p in chunk)
        parts.append(fetch(SERVICES[year], f"ParcelID IN ({ids})", with_geom=False))
    df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    if not df.empty:
        df["snapshot_year"] = year
    return df


if __name__ == "__main__":
    years = [int(y) for y in sys.argv[1:]] or sorted(SERVICES)
    for y in years:
        download_year(y)
