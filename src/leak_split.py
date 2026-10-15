"""How do cheap rentals disappear in the City of Atlanta (Fulton part)?

Compares three flows over roughly the same years:
  1. Physical loss  — units in lower-cost 2-49 unit buildings that were demolished / rebuilt / merged
                      (parcel data, 2019 -> 2024)
  2. Rent-driven loss — fall in renter units below a real (CPI-adjusted) rent threshold,
                      ACS 5-year 2017-21 vs 2020-24, with margins of error
  3. LIHTC inflow   — low-income units placed in service (HUD LIHTC database), new vs acquisition/rehab

Usage:
    python src/leak_split.py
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

CPI = {2021: 270.970, 2024: 313.689}            # CPI-U annual averages
EDGES = [0, 100, 150, 200, 250, 300, 350, 400, 450, 500, 550, 600, 650, 700, 750, 800, 900, 1000,
         1250, 1500, 2000, 2500, 3000, 3500]     # B25063 cash-rent bins E003..E026 lower edges


def acs_under(y: int, threshold: float, tracts: set) -> tuple[float, float, float]:
    a = pd.read_csv(DATA_RAW / "acs" / f"acs5_{y}_b25063_fulton_tracts.psv", sep="|", dtype={"GEO_ID": str})
    a = a[a["GEO_ID"].str[-11:].isin(tracts)]
    est, var = 0.0, 0.0
    for i, lo in enumerate(EDGES):
        hi = EDGES[i + 1] if i + 1 < len(EDGES) else np.inf
        e = pd.to_numeric(a[f"B25063_E{i + 3:03d}"], errors="coerce").fillna(0)
        m = pd.to_numeric(a[f"B25063_M{i + 3:03d}"], errors="coerce").fillna(0)
        if hi <= threshold:
            w = 1.0
        elif lo < threshold < hi:
            w = (threshold - lo) / (hi - lo)       # linear interpolation inside the bin
        else:
            continue
        est += w * e.sum()
        var += (w ** 2) * (m ** 2).sum()
    renters = pd.to_numeric(a["B25063_E001"], errors="coerce").sum()
    return est, 1.0 * np.sqrt(var), renters   # MOE at 90% (ACS convention), approx. for sums


def city_tracts() -> set:
    feats = json.loads((DATA_RAW / "acs" / "fulton_tracts_2020.geojson").read_text())["features"]
    geoms, ids = [shape(f["geometry"]) for f in feats], [f["properties"]["GEOID"] for f in feats]
    tree = STRtree(geoms)
    p = pd.read_csv(DATA_PROCESSED / "parcel_panel.csv.gz", usecols=["year", "lat", "lon"])
    p = p[p["year"] == 2021]
    hits = {ids[h[0]] for la, lo in zip(p["lat"], p["lon"])
            if len(h := tree.query(Point(lo, la), predicate="intersects"))}
    return hits


def main() -> None:
    tracts = city_tracts()
    infl = CPI[2024] / CPI[2021]
    rows = []
    for t21 in (1000, 1250):
        t24 = t21 * infl
        e21, m21, r21 = acs_under(2021, t21, tracts)
        e24, m24, r24 = acs_under(2024, t24, tracts)
        rows.append({"threshold (2021 $)": t21, "same in 2024 $": round(t24),
                     "units 2017-21": round(e21), "MOE": round(m21),
                     "units 2020-24": round(e24), "MOE ": round(m24),
                     "change": round(e24 - e21), "MOE of change": round(np.hypot(m21, m24)),
                     "renters 2017-21": round(r21), "renters 2020-24": round(r24)})
    acs_tab = pd.DataFrame(rows)
    print(f"{len(tracts)} Fulton tracts containing City of Atlanta multi-unit parcels; CPI factor {infl:.3f}")
    print(acs_tab.to_string(index=False))

    ev = pd.read_csv(DATA_PROCESSED / "events_validated_2019_2024.csv.gz")
    phys = ev[ev["loss_structural"]]
    phys_low = int(phys.loc[phys["lower_cost"], "LivUnits"].sum())
    print(f"\nPhysical loss 2019->2024 (parcel data, 2-49 unit buildings): all {int(phys['LivUnits'].sum()):,} units; "
          f"lower-cost {phys_low:,} units (~{phys_low / 5:,.0f}/yr)")

    g = pd.read_csv(DATA_RAW / "lihtc" / "hud_lihtcpub_ga.csv", dtype=str)
    a = g[g["PLACE2020"].eq("4000") & g["FIPS2020"].str.startswith("13121")].copy()
    for c in ["YR_PIS", "LI_UNITS", "TYPE"]:
        a[c] = pd.to_numeric(a[c], errors="coerce")
    a["kind"] = a["TYPE"].map({1: "new", 2: "acq_rehab", 3: "both"}).fillna("unknown")
    win = a[a["YR_PIS"].between(2020, 2024)]
    inflow = win.groupby("kind")["LI_UNITS"].sum()
    print("\nLIHTC low-income units placed in service 2020-2024, City of Atlanta (Fulton):")
    print(inflow.astype(int).to_string())

    OUTPUTS.mkdir(exist_ok=True)
    acs_tab.to_csv(OUTPUTS / "acs_cheap_units_change.csv", index=False)
    a.groupby(["YR_PIS", "kind"])["LI_UNITS"].sum().unstack(fill_value=0).to_csv(OUTPUTS / "lihtc_pis_by_year.csv")


if __name__ == "__main__":
    main()
