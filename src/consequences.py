"""Step 6a: what replaced the lost buildings?

For every parcel with a structural loss between 2019 and 2024, look at whatever parcel sits on the same
spot in 2024: how many units, and how valuable per unit, compared with how the market moved.

Usage:
    python src/consequences.py        # resumable; caches lookups in data/raw/parcels/after_2024_cache.json
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "ingest"))
from config import DATA_PROCESSED, DATA_RAW, OUTPUTS  # noqa: E402
from parcels import SERVICES, query  # noqa: E402

Y0, Y1 = 2019, 2024
CACHE = DATA_RAW / "parcels" / f"after_{Y1}_cache.json"
BUDGET_S = 150


def after_record(lat, lon) -> dict:
    d = query(SERVICES[Y1], {"geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
                             "spatialRel": "esriSpatialRelIntersects",
                             "outFields": "ParcelID,LivUnits,TotAppr,ImprAppr,LandAppr,Owner,LUCode",
                             "returnGeometry": "false"})
    return d["features"][0]["attributes"] if d["features"] else {}


def collect(lost: pd.DataFrame) -> dict:
    import time
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    t0 = time.time()
    for r in lost.itertuples(index=False):
        if r.ParcelID in cache:
            continue
        if time.time() - t0 > BUDGET_S:
            print("time budget reached; run again to continue")
            break
        cache[r.ParcelID] = after_record(r.lat, r.lon)
    CACHE.write_text(json.dumps(cache))
    return cache


def main() -> None:
    ev = pd.read_csv(DATA_PROCESSED / f"events_validated_{Y0}_{Y1}.csv.gz", dtype={"ParcelID": str})
    lost = ev[ev["loss_structural"]].copy()
    cache = collect(lost)
    done = lost["ParcelID"].isin(cache)
    print(f"looked up {done.sum()} / {len(lost)} lost parcels")
    if done.sum() < len(lost):
        return

    a = pd.DataFrame([{"ParcelID": k, **{f"after_{kk}": vv for kk, vv in v.items()}} for k, v in cache.items()])
    m = lost.merge(a, on="ParcelID", how="left")
    m["after_units"] = m["after_LivUnits"].fillna(0)
    m["after_value_pu"] = m["after_TotAppr"] / m["after_units"].where(m["after_units"] > 0)
    # one large new development can sit on many old lots: count each 2024 parcel once
    m["after_key"] = m["after_ParcelID"].fillna(m["ParcelID"]).str.strip()
    m["replacement"] = np.select(
        [m["after_units"] == 0, m["after_units"] == 1, m["after_units"] > m["LivUnits"]],
        ["vacant / non-residential", "single-family home", "larger multifamily"], "smaller multifamily")

    # market benchmark: value-per-unit growth of stable parcels in the same size class
    stable = ev[ev["outcome"] == "stable"].copy()
    p = pd.read_csv(DATA_PROCESSED / "parcel_panel.csv.gz", dtype={"ParcelID": str})
    v1 = p[p["year"] == Y1].set_index("ParcelID")["value_per_unit"]
    stable["growth"] = stable["ParcelID"].map(v1) / stable["value_per_unit"]
    bench = stable.groupby("size_class")["growth"].median()
    m["growth"] = m["after_value_pu"] / m["value_per_unit"]
    m["growth_vs_market"] = m["growth"] / m["size_class"].map(bench)

    m.to_csv(DATA_PROCESSED / f"replacements_{Y0}_{Y1}.csv.gz", index=False)

    print("\nMarket benchmark (stable parcels, value per unit growth 2019->2024):")
    print(bench.round(2).to_string())
    print("\nWhat replaced lost buildings (parcels / units before / units after on same spot):")
    t = m.groupby(["lower_cost", "replacement"]).agg(parcels=("ParcelID", "size"),
                                                     units_before=("LivUnits", "sum"))
    print(t.to_string())
    print("\nValue per unit after vs before, among replacements with units (median):")
    print(m[m["after_units"] > 0].groupby(["lower_cost", "replacement"])[["growth", "growth_vs_market"]]
          .median().round(2).to_string())
    # units: count each after-parcel once
    uniq = m.drop_duplicates("after_key")
    print(f"\nUnits before (lost parcels): {int(m['LivUnits'].sum()):,}; "
          f"units after on same footprints (each new parcel once): {int(uniq['after_units'].sum()):,}")
    lc = m[m["lower_cost"]]
    lcu = lc.drop_duplicates("after_key")
    print(f"Lower-cost only — before: {int(lc['LivUnits'].sum()):,} units at median "
          f"${lc['value_per_unit'].median():,.0f}/unit; after: {int(lcu['after_units'].sum()):,} units at median "
          f"${lcu.loc[lcu['after_units'] > 0, 'after_value_pu'].median():,.0f}/unit")
    OUTPUTS.mkdir(exist_ok=True)
    t.to_csv(OUTPUTS / "replacement_summary.csv")


if __name__ == "__main__":
    main()
