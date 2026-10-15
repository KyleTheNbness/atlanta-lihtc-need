"""Step 6b: did neighbourhoods that lost more small/cheap rental buildings lose more low-rent housing?

Exposure: share of a tract's 2017 small multi-unit stock (2-49 units) lost 2017->2021 (structural loss).
Outcome: change in renter units with gross rent under $1,000 and in median gross rent,
ACS 5-year 2017-21 vs 2020-24 (nominal dollars; overlapping years, so read as descriptive).

Usage:
    python src/consequences_tracts.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from shapely.geometry import Point, shape
from shapely.strtree import STRtree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import DATA_PROCESSED, DATA_RAW, OUTPUTS  # noqa: E402

ACS = DATA_RAW / "acs"
UNDER_1000 = [f"B25063_E{i:03d}" for i in range(3, 20)]   # $0 - $999 gross rent


def acs(y: int) -> pd.DataFrame:
    a = pd.read_csv(ACS / f"acs5_{y}_b25063_fulton_tracts.psv", sep="|", dtype={"GEO_ID": str})
    b = pd.read_csv(ACS / f"acs5_{y}_b25064_fulton_tracts.psv", sep="|", dtype={"GEO_ID": str})
    out = pd.DataFrame({"GEOID": a["GEO_ID"].str[-11:],
                        "renters": pd.to_numeric(a["B25063_E001"], errors="coerce"),
                        "under_1000": a[UNDER_1000].apply(pd.to_numeric, errors="coerce").sum(axis=1)})
    out["median_rent"] = pd.to_numeric(b["B25064_E001"], errors="coerce").values
    return out.set_index("GEOID")


def tract_of(lat, lon) -> list:
    feats = json.loads((ACS / "fulton_tracts_2020.geojson").read_text())["features"]
    geoms = [shape(f["geometry"]) for f in feats]
    ids = [f["properties"]["GEOID"] for f in feats]
    tree = STRtree(geoms)
    out = []
    for la, lo in zip(lat, lon):
        hit = tree.query(Point(lo, la), predicate="intersects")
        out.append(ids[hit[0]] if len(hit) else None)
    return out


def main() -> None:
    f = pd.read_csv(DATA_PROCESSED / "features_2017.csv.gz", dtype={"ParcelID": str})
    lab = pd.read_csv(DATA_PROCESSED / "labels_2017_2021.csv.gz", dtype={"ParcelID": str})
    d = f.merge(lab[["ParcelID", "loss"]], on="ParcelID")
    d["GEOID"] = tract_of(d["lat"], d["lon"])
    g = d.groupby("GEOID").agg(stock_units=("LivUnits", "sum"),
                               lost_units=("LivUnits", lambda s: s[d.loc[s.index, "loss"]].sum()),
                               lowcost_units=("LivUnits", lambda s: s[d.loc[s.index, "lower_cost"]].sum()))
    a21, a24 = acs(2021), acs(2024)
    t = g.join(a21.add_suffix("_21")).join(a24.add_suffix("_24"))
    t = t[(t["stock_units"] >= 20) & (t["renters_21"] >= 200)].copy()
    t["loss_share"] = t["lost_units"] / t["stock_units"]
    t["chg_under_1000_pct"] = t["under_1000_24"] / t["under_1000_21"] - 1
    t["chg_under_1000_per_100_renters"] = (t["under_1000_24"] - t["under_1000_21"]) / t["renters_21"] * 100
    t["chg_median_rent_pct"] = t["median_rent_24"] / t["median_rent_21"] - 1
    t["exposure"] = pd.cut(t["loss_share"], [-1, 0, t.loc[t["loss_share"] > 0, "loss_share"].median(), 2],
                           labels=["no loss", "some loss", "high loss"])
    t["base_rent_tercile"] = pd.qcut(t["median_rent_21"], 3, labels=["low-rent", "mid-rent", "high-rent"])

    cols = ["chg_under_1000_per_100_renters", "chg_under_1000_pct", "chg_median_rent_pct"]
    print(f"{len(t)} Atlanta tracts with >=20 small multi-unit units and >=200 renter households")
    print("\nBy exposure (median):")
    print(t.groupby("exposure", observed=True)[cols].median().round(3).join(
        t.groupby("exposure", observed=True).size().rename("tracts")).to_string())
    print("\nBy exposure within baseline-rent tercile (median change in <$1,000 units per 100 renters):")
    print(t.pivot_table(index="base_rent_tercile", columns="exposure", values=cols[0], aggfunc="median",
                        observed=True).round(2).to_string())

    # simple OLS with controls (numpy)
    X = pd.DataFrame({"const": 1.0, "loss_share": t["loss_share"],
                      "log_rent_21": np.log(t["median_rent_21"]),
                      "share_under_1000_21": t["under_1000_21"] / t["renters_21"]}).dropna()
    y = t.loc[X.index, cols[0]]
    beta, *_ = np.linalg.lstsq(X.values, y.values, rcond=None)
    resid = y.values - X.values @ beta
    n, k = X.shape
    se = np.sqrt(np.diag(np.linalg.inv(X.T @ X) * (resid @ resid) / (n - k)))
    print("\nOLS: change in <$1,000 units per 100 renters ~ loss share + baseline controls")
    print(pd.DataFrame({"coef": beta, "se": se, "t": beta / se}, index=X.columns).round(3).to_string())
    t.to_csv(DATA_PROCESSED / "tract_consequences.csv")
    OUTPUTS.mkdir(exist_ok=True)


if __name__ == "__main__":
    main()
