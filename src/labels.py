"""Structural loss labels for any window (y0 -> y1), without permits, so train and test windows
use the same definition (permits only exist from 2019).

loss = building stopped being multi-unit rental stock by y1:
  - rebuilt/upgraded to a single unit, or demolished to vacant      (from "to_single")
  - merged into a larger development, or now single/vacant          (from "id_gone", spatial check)
  - fewer living units than at y0                                    ("units_down")

Usage:
    python src/labels.py 2017 2021
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "ingest"))
from config import DATA_PROCESSED  # noqa: E402
from parcels import FIELDS, SERVICES, lookup_ids, query  # noqa: E402
from stock import load_panel  # noqa: E402
from transitions import classify  # noqa: E402


def type_to_single(tr: pd.DataFrame, y1: int) -> pd.Series:
    ts = tr[tr["outcome"] == "to_single"]
    if ts.empty:
        return pd.Series(dtype=object)
    after = (lookup_ids(y1, ts["ParcelID"].tolist())[["ParcelID", "ImprAppr", "LivUnits"]]
             .rename(columns={"ImprAppr": "ImprAppr_y1", "LivUnits": "LivUnits_y1"}))
    m = ts[["ParcelID", "ImprAppr"]].merge(after, on="ParcelID")
    ratio = m["ImprAppr_y1"] / m["ImprAppr"].where(m["ImprAppr"] > 0)
    t = pd.Series(pd.cut(ratio, [-1, 0.05, 0.8, 1.6, 1e12],
               labels=["demolished_vacant", "value_down", "similar_value", "rebuilt_or_upgraded"]).astype(str).values)
    t[(m["LivUnits_y1"].fillna(0) == 0).values] = "demolished_vacant"
    return pd.Series(t.values, index=m["ParcelID"])


def type_id_gone(tr: pd.DataFrame, y1: int) -> pd.Series:
    out = {}
    for r in tr[tr["outcome"] == "id_gone"].itertuples(index=False):
        d = query(SERVICES[y1], {"geometry": f"{r.lon},{r.lat}", "geometryType": "esriGeometryPoint",
                                 "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
                                 "outFields": "LivUnits", "returnGeometry": "false"})
        u = d["features"][0]["attributes"]["LivUnits"] if d["features"] else None
        if u is None:
            out[r.ParcelID] = "unknown"
        elif u > r.LivUnits:
            out[r.ParcelID] = "merged_into_larger_development"
        elif u < 2:
            out[r.ParcelID] = "now_single_or_vacant"
        else:
            out[r.ParcelID] = "renumbered_similar"
    return pd.Series(out, dtype=object)


def make_labels(panel: pd.DataFrame, y0: int, y1: int) -> pd.DataFrame:
    tr = classify(panel, y0, y1)
    tr["detail"] = tr["ParcelID"].map(pd.concat([type_to_single(tr, y1), type_id_gone(tr, y1)]))
    tr["loss"] = (tr["detail"].isin(["demolished_vacant", "rebuilt_or_upgraded",
                                     "merged_into_larger_development", "now_single_or_vacant"])
                  | tr["outcome"].eq("units_down"))
    return tr[["ParcelID", "y0", "y1", "outcome", "detail", "loss"]]


if __name__ == "__main__":
    y0, y1 = int(sys.argv[1]), int(sys.argv[2])
    lab = make_labels(load_panel(), y0, y1)
    out = DATA_PROCESSED / f"labels_{y0}_{y1}.csv.gz"
    lab.to_csv(out, index=False)
    print(f"{y0}->{y1}: {len(lab):,} parcels, {int(lab['loss'].sum())} losses ({lab['loss'].mean():.1%}) -> {out.name}")
