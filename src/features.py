"""Step 4: parcel features at a base year t, using only information available at t
(t and t-LOOKBACK snapshots, plus static location layers).

Usage:
    python src/features.py 2017 2021      # builds features for each base year
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import DATA_PROCESSED, DATA_RAW  # noqa: E402
from stock import flag_stock, load_panel  # noqa: E402

LOOKBACK = 2
KM_PER_DEG_LAT = 111.0
KM_PER_DEG_LON = 111.0 * math.cos(math.radians(33.75))


def _xy(lat, lon):
    return np.asarray(lon) * KM_PER_DEG_LON, np.asarray(lat) * KM_PER_DEG_LAT


def dist_to_points(lat, lon, pts_lat, pts_lon) -> np.ndarray:
    x, y = _xy(lat, lon)
    px, py = _xy(pts_lat, pts_lon)
    return np.sqrt((x[:, None] - px[None, :]) ** 2 + (y[:, None] - py[None, :]) ** 2).min(axis=1)


def dist_to_line(lat, lon, line_coords) -> np.ndarray:
    x, y = _xy(lat, lon)
    best = np.full(len(x), np.inf)
    for (lo1, la1), (lo2, la2) in zip(line_coords[:-1], line_coords[1:]):
        ax, ay = _xy(la1, lo1)
        bx, by = _xy(la2, lo2)
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy or 1e-12
        t = np.clip(((x - ax) * dx + (y - ay) * dy) / L2, 0, 1)
        best = np.minimum(best, np.hypot(x - (ax + t * dx), y - (ay + t * dy)))
    return best


def location_features(df: pd.DataFrame) -> pd.DataFrame:
    geo = DATA_RAW / "geo"
    st = json.loads((geo / "marta_rail_stations.geojson").read_text())["features"]
    s_lon = [f["geometry"]["coordinates"][0] for f in st]
    s_lat = [f["geometry"]["coordinates"][1] for f in st]
    bl = json.loads((geo / "beltline_corridor.geojson").read_text())["features"][0]["geometry"]
    lines = bl["coordinates"] if bl["type"] == "MultiLineString" else [bl["coordinates"]]
    d_bl = np.full(len(df), np.inf)
    for ln in lines:
        d_bl = np.minimum(d_bl, dist_to_line(df["lat"], df["lon"], ln))
    out = pd.DataFrame(index=df.index)
    out["km_to_marta"] = dist_to_points(df["lat"], df["lon"], s_lat, s_lon)
    out["km_to_beltline"] = d_bl
    out["within_half_mile_beltline"] = out["km_to_beltline"] <= 0.8
    return out


def build(panel: pd.DataFrame, t: int, sizes=None) -> pd.DataFrame:
    base = flag_stock(panel, t, sizes)
    now = panel[panel["year"] == t]
    prev = panel[panel["year"] == t - LOOKBACK].set_index("ParcelID")

    f = base[["ParcelID", "LivUnits", "size_class", "lower_cost", "value_per_unit", "impr_per_unit",
              "land_share", "owner_is_entity", "NbrHood", "lat", "lon", "Owner", "OwnerAddr2", "Address"]].copy()
    f["log_value_pu"] = np.log1p(f["value_per_unit"])
    f["log_impr_pu"] = np.log1p(f["impr_per_unit"])
    f["value_pct_in_size"] = base.groupby("size_class", observed=True)["value_per_unit"].rank(pct=True)
    f["impr_pct_in_size"] = base.groupby("size_class", observed=True)["impr_per_unit"].rank(pct=True)
    # property key: one apartment complex can be recorded as many lots with one owner
    street = f["Address"].fillna("").str.replace(r"\s+(LOT|UNIT|BLDG|#).*$", "", regex=True).str.strip()
    multi = f.groupby(["Owner", "NbrHood"])["ParcelID"].transform("count") >= 3
    f["property_id"] = np.where(multi, f["Owner"].fillna("") + "|" + f["NbrHood"].fillna("").astype(str),
                                f["ParcelID"])
    f["street_address"] = street
    f["out_of_state_owner"] = ~f["OwnerAddr2"].fillna("").str.contains(r"\bGA\b")
    portfolio = now.groupby("Owner")["ParcelID"].count()
    f["owner_portfolio"] = f["Owner"].map(portfolio).fillna(1)

    p = f["ParcelID"].map(prev["Owner"]) if not prev.empty else pd.Series(np.nan, index=f.index)
    f["owner_changed_recent"] = (p.notna() & (p.str.strip() != f["Owner"].str.strip())).astype(int)
    f["value_growth_recent"] = f["value_per_unit"] / f["ParcelID"].map(prev["value_per_unit"])
    city_growth = (now["value_per_unit"].median()
                   / panel.loc[panel["year"] == t - LOOKBACK, "value_per_unit"].median())
    f["rel_value_growth_recent"] = f["value_growth_recent"] / city_growth
    f["land_share_change"] = f["land_share"] - f["ParcelID"].map(prev["land_share"])

    # neighbourhood (assessor NbrHood code), computed on all multi-unit parcels
    nb_now = now.groupby("NbrHood")["value_per_unit"].median()
    nb_prev = panel[panel["year"] == t - LOOKBACK].groupby("NbrHood")["value_per_unit"].median()
    f["nbhd_value_growth"] = f["NbrHood"].map(nb_now / nb_prev)
    f["rel_nbhd_value_growth"] = f["nbhd_value_growth"] / city_growth
    prev_ids = panel[panel["year"] == t - LOOKBACK][["ParcelID", "NbrHood"]]
    prev_ids = prev_ids.assign(still_multi=prev_ids["ParcelID"].isin(set(now["ParcelID"])))
    f["nbhd_recent_multi_loss"] = f["NbrHood"].map(1 - prev_ids.groupby("NbrHood")["still_multi"].mean())
    f["nbhd_entity_share"] = f["NbrHood"].map(now.groupby("NbrHood")["owner_is_entity"].mean())

    f = pd.concat([f, location_features(f)], axis=1)
    f["base_year"] = t
    return f.drop(columns=["OwnerAddr2"])


if __name__ == "__main__":
    panel = load_panel()
    for t in [int(a) for a in sys.argv[1:]]:
        f = build(panel, t)
        out = DATA_PROCESSED / f"features_{t}.csv.gz"
        f.to_csv(out, index=False)
        print(f"{t}: {len(f):,} parcels, {f.shape[1]} columns -> {out.name}")
        print(f.describe().T[["mean", "50%"]].round(3).to_string())
