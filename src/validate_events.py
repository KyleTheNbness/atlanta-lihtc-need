"""Step 3: check the parcel-based events against building permits, and look inside
the ambiguous outcomes ("to_single", "id_gone").

Inputs : data/processed/transitions_2019_2024.csv.gz, data/processed/permits_classified.csv
Outputs: data/processed/events_validated_2019_2024.csv.gz and printed summary tables

Usage:
    python src/validate_events.py
"""
import json
import sys
from pathlib import Path

import pandas as pd
from shapely.geometry import Point, shape
from shapely.strtree import STRtree

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "ingest"))
from config import DATA_PROCESSED, DATA_RAW  # noqa: E402
from parcels import SERVICES, FIELDS, lookup_ids, query  # noqa: E402

Y0, Y1 = 2019, 2024
POLY_CACHE = DATA_RAW / "parcels" / f"stock_{Y0}_polygons.json"


def stock_polygons(ids: list[str]) -> dict:
    """ParcelID -> GeoJSON polygon (WGS84) for the baseline year; cached."""
    if POLY_CACHE.exists():
        return json.loads(POLY_CACHE.read_text())
    polys = {}
    for i in range(0, len(ids), 80):
        chunk = ",".join("'" + p + "'" for p in ids[i:i + 80])
        data = query(SERVICES[Y0], {"where": f"ParcelID IN ({chunk})", "outFields": "ParcelID",
                                    "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 6})
        for f in data["features"]:
            polys[f["attributes"]["ParcelID"].strip()] = {"type": "Polygon", "coordinates": f["geometry"]["rings"]}
    POLY_CACHE.write_text(json.dumps(polys))
    return polys


def permits_on_parcels(trans: pd.DataFrame) -> pd.DataFrame:
    permits = pd.read_csv(DATA_PROCESSED / "permits_classified.csv", dtype=str)
    permits["lat"] = pd.to_numeric(permits["latitude"], errors="coerce")
    permits["lon"] = pd.to_numeric(permits["longitude"], errors="coerce")
    permits["opened"] = pd.to_datetime(permits["DATE OPENED"], errors="coerce")
    permits = permits.dropna(subset=["lat", "lon"])
    # relevant work after the baseline roll was set (Jan 1 2019)
    permits = permits[permits["opened"] >= f"{Y0}-01-01"]

    polys = stock_polygons(trans["ParcelID"].tolist())
    ids = list(polys)
    geoms = [shape(polys[i]) for i in ids]
    tree = STRtree(geoms)
    hits = []
    for r in permits.itertuples(index=False):
        pt = Point(r.lon, r.lat)
        for j in tree.query(pt, predicate="intersects"):
            hits.append((ids[j], r.event_type, r._2))  # _2 = RECORD TYPE
    h = pd.DataFrame(hits, columns=["ParcelID", "event_type", "record_type"])
    flags = pd.DataFrame({"ParcelID": trans["ParcelID"]}).drop_duplicates()
    for col, cond in {
        "permit_demolition": h["event_type"].isin(["mf_demolition", "small_mf_demolition"])
                             | h["record_type"].str.contains("Demolition", na=False),
        "permit_major_rehab": h["event_type"].eq("mf_major_rehab"),
        "permit_new_building": h["record_type"].str.contains("New", na=False),
        "permit_any_alteration": h["record_type"].str.contains("Alteration|Addition|Conversion", na=False),
    }.items():
        flags[col] = flags["ParcelID"].isin(h.loc[cond, "ParcelID"])
    flags["permit_any"] = flags["ParcelID"].isin(h["ParcelID"])
    return flags


def inspect_to_single(trans: pd.DataFrame) -> pd.DataFrame:
    ts = trans[trans["outcome"] == "to_single"]
    after = lookup_ids(Y1, ts["ParcelID"].tolist())[["ParcelID", "ImprAppr", "LivUnits", "LUCode", "Owner"]]
    m = ts.merge(after, on="ParcelID", suffixes=("", "_y1"))
    ratio = m["ImprAppr_y1"] / m["ImprAppr"].where(m["ImprAppr"] > 0)
    m["to_single_type"] = pd.cut(ratio, [-1, 0.05, 0.8, 1.6, 1e9],
                                 labels=["demolished_vacant", "value_down", "similar_value", "rebuilt_or_upgraded"])
    m.loc[m["LivUnits_y1"] == 0, "to_single_type"] = "demolished_vacant"
    return m[["ParcelID", "to_single_type", "ImprAppr_y1", "LivUnits_y1", "LUCode_y1"]]


def inspect_id_gone(trans: pd.DataFrame) -> pd.DataFrame:
    gone = trans[trans["outcome"] == "id_gone"]
    rows = []
    for r in gone.itertuples(index=False):
        data = query(SERVICES[Y1], {"geometry": f"{r.lon},{r.lat}", "geometryType": "esriGeometryPoint",
                                    "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
                                    "outFields": ",".join(FIELDS), "returnGeometry": "false"})
        f = data["features"][0]["attributes"] if data["features"] else {}
        rows.append({"ParcelID": r.ParcelID, "new_ParcelID": (f.get("ParcelID") or "").strip(),
                     "units_y1": f.get("LivUnits"), "impr_y1": f.get("ImprAppr"), "owner_y1": f.get("Owner")})
    g = pd.DataFrame(rows)
    g = g.merge(gone[["ParcelID", "LivUnits"]], on="ParcelID")
    g["id_gone_type"] = "unknown"
    g.loc[g["units_y1"].fillna(0) > g["LivUnits"], "id_gone_type"] = "merged_into_larger_development"
    g.loc[(g["units_y1"] <= g["LivUnits"]) & (g["units_y1"] >= 2), "id_gone_type"] = "renumbered_similar"
    g.loc[g["units_y1"].fillna(0) < 2, "id_gone_type"] = "now_single_or_vacant"
    return g


def add_labels(ev: pd.DataFrame) -> pd.DataFrame:
    """loss_structural: the building physically stopped being multi-unit rental stock.
    loss_any: structural OR a value jump backed by a permit (likely renovation to higher rents)."""
    structural = (ev["to_single_type"].isin(["demolished_vacant", "rebuilt_or_upgraded"])
                  | ev["id_gone_type"].isin(["merged_into_larger_development", "now_single_or_vacant"])
                  | ev["outcome"].eq("units_down")
                  | ev["permit_demolition"].fillna(False).astype(bool))
    jump = ev["outcome"].eq("value_jump") & ev["permit_any"].fillna(False).astype(bool)
    ev["loss_structural"] = structural
    ev["loss_any"] = structural | jump
    return ev


def main() -> None:
    trans = pd.read_csv(DATA_PROCESSED / f"transitions_{Y0}_{Y1}.csv.gz", dtype={"ParcelID": str})
    flags = permits_on_parcels(trans)
    ev = trans.merge(flags, on="ParcelID", how="left")
    ev = ev.merge(inspect_to_single(trans), on="ParcelID", how="left")
    ev = ev.merge(inspect_id_gone(trans)[["ParcelID", "new_ParcelID", "units_y1", "id_gone_type"]],
                  on="ParcelID", how="left")
    ev = add_labels(ev)
    ev.to_csv(DATA_PROCESSED / f"events_validated_{Y0}_{Y1}.csv.gz", index=False)

    cols = ["permit_any", "permit_demolition", "permit_major_rehab", "permit_new_building", "permit_any_alteration"]
    print("Share of parcels with a permit 2019-2024, by outcome (%):")
    print((ev.groupby("outcome")[cols].mean() * 100).round(1).to_string())
    print("\nvalue_jump split by lower_cost:")
    print((ev[ev.outcome == "value_jump"].groupby("lower_cost")[cols].mean() * 100).round(1).to_string())
    print("\nto_single breakdown:")
    print(pd.crosstab(ev["to_single_type"], ev["lower_cost"]).to_string())
    print("\nLoss rate by size and cost (%):")
    print((ev.groupby(["size_class", "lower_cost"])[["loss_structural", "loss_any"]].mean() * 100).round(1).to_string())
    print("\nid_gone breakdown:")
    print(pd.crosstab(ev["id_gone_type"], ev["lower_cost"]).to_string())


if __name__ == "__main__":
    main()
