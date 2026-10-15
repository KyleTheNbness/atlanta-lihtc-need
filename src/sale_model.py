"""Early warning for preservation buyers: which lower-cost 5-199 unit rental properties are likely to be
sold to a company (LLC / LP / INC ...) in the next two years?

Why this target: most cheap rentals are lost while the building still stands (rents reset after a sale),
and a sale is the last moment a mission-driven buyer can step in. Sales are also far more common than
demolitions, so the model has more to learn from.

Label  : owner changes to a company-type entity in year t+1 or t+2 (small name edits are not sales).
Train  : base years 2017-2020 (labels up to 2022).   Test: base year 2023 (labels 2024-2025).
Unit   : property (same owner + same assessor neighbourhood, 3+ lots, are one property).
Output : outputs/sale_model_*.csv; data/processed/outreach_list_2025.csv and recent_company_purchases_2024_25.csv.

Usage:
    python src/sale_model.py
"""
import difflib
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score, average_precision_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "ingest"))
from config import DATA_PROCESSED, OUTPUTS  # noqa: E402
from features import build  # noqa: E402
from model import logistic  # noqa: E402
from stock import ENTITY, load_panel  # noqa: E402

SIZES = ["5-19", "20-49", "50-199"]
H = 2
TRAIN_BASES, TEST_BASE, NOW = [2017, 2018, 2019, 2020], 2023, 2025
FEATS = ["value_pct_in_size", "impr_pct_in_size", "land_share", "rel_value_growth_recent",
         "owner_is_entity", "out_of_state_owner", "owner_portfolio", "tenure_years",
         "nbhd_sale_rate", "nbhd_entity_share", "km_to_marta", "km_to_beltline", "within_half_mile_beltline"]


def _norm(s) -> str:
    s = re.sub(r"[^A-Z0-9 ]", " ", str(s).upper())
    return re.sub(r"\s+", " ", s).strip()


def owner_events(panel: pd.DataFrame) -> pd.DataFrame:
    """One row per parcel-year with: real owner change? sale to a company?"""
    p = panel[["ParcelID", "year", "Owner", "NbrHood"]].sort_values(["ParcelID", "year"]).copy()
    p["prev"] = p.groupby("ParcelID")["Owner"].shift()
    a, b = p["Owner"].map(_norm), p["prev"].map(_norm)
    sim = [difflib.SequenceMatcher(None, x, y).ratio() if y else 1.0 for x, y in zip(a, b)]
    first_same = a.str.split().str[0] == b.str.split().str[0]
    p["owner_change"] = p["prev"].notna() & (np.array(sim) < 0.85) & ~first_same
    p["sale_to_entity"] = p["owner_change"] & p["Owner"].fillna("").str.upper().str.contains(ENTITY, regex=True)
    # years since last owner change (left-censored at 2015)
    tenure, last = [], {}
    for r in p.itertuples(index=False):
        if r.ParcelID not in last or r.owner_change:
            last[r.ParcelID] = r.year
        tenure.append(r.year - last[r.ParcelID])
    p["tenure_years"] = tenure
    return p


def dataset(panel, ev, t, with_label=True) -> pd.DataFrame:
    f = build(panel, t, SIZES)
    e_t = ev[ev["year"] == t].set_index("ParcelID")
    f["tenure_years"] = f["ParcelID"].map(e_t["tenure_years"]).fillna(0)
    recent = ev[ev["year"].between(t - 1, t)]
    f["nbhd_sale_rate"] = f["NbrHood"].map(recent.groupby("NbrHood")["sale_to_entity"].mean()).fillna(0)
    if with_label:
        fut = ev[ev["year"].between(t + 1, t + H)].groupby("ParcelID")["sale_to_entity"].any()
        f["sold"] = f["ParcelID"].map(fut).astype("boolean").fillna(False).astype(int)
    for c in ["owner_is_entity", "out_of_state_owner", "within_half_mile_beltline"]:
        f[c] = f[c].astype(float)
    f["rel_value_growth_recent"] = f["rel_value_growth_recent"].clip(0, 5)
    # collapse to properties
    w = f["LivUnits"]
    g = f.groupby("property_id")
    out = pd.DataFrame({c: (f[c] * w).groupby(f["property_id"]).sum() / w.groupby(f["property_id"]).sum()
                        for c in FEATS})
    out["LivUnits"] = g["LivUnits"].sum()
    out["n_parcels"] = g.size()
    out = out.join(g[["Owner", "street_address", "NbrHood", "lat", "lon", "ParcelID"]].first())
    out["lower_cost"] = out["value_pct_in_size"] <= 0.5
    out["size_class"] = pd.cut(out["LivUnits"], [4, 19, 49, 10**6], labels=["5-19", "20-49", "50+"]).astype(str)
    if with_label:
        out["sold"] = g["sold"].max()
    out["base_year"] = t
    return out.reset_index()


def pk(y, s, k):
    return y[np.argsort(-s)[:k]].mean()


def main() -> None:
    panel = load_panel()
    ev = owner_events(panel)
    yearly = ev[ev["year"] > 2015].groupby("year")["sale_to_entity"].mean()
    print("Share of multi-unit parcels sold to a company each year:", yearly.round(3).to_dict())

    train = pd.concat([dataset(panel, ev, t) for t in TRAIN_BASES], ignore_index=True)
    test = dataset(panel, ev, TEST_BASE)
    print(f"train {len(train):,} property-years ({train.sold.mean():.1%} sold within {H}y); "
          f"test {len(test):,} properties ({test.sold.mean():.1%})")

    mdl = logistic(FEATS).fit(train[FEATS + ["size_class"]], train["sold"])
    s = mdl.predict_proba(test[FEATS + ["size_class"]])[:, 1]
    y = test["sold"].values
    rows = [("model", s), ("baseline: cheapest first", -test["value_pct_in_size"].values),
            ("baseline: longest-held first", test["tenure_years"].values)]
    res = pd.DataFrame([{"ranking": n, "AUC": roc_auc_score(y, sc), "PR_AUC": average_precision_score(y, sc),
                         "base_rate": y.mean(), **{f"P@{k}": pk(y, sc, k) for k in (25, 50, 100)}}
                        for n, sc in rows]).set_index("ranking")
    print("\nTEST (base 2023 -> sold to a company in 2024-2025), all 5-199 unit properties")
    print(res.round(3).to_string())
    lc = test["lower_cost"].values
    print(f"\nLower-cost subset: n={lc.sum()}, sold={y[lc].sum()}, AUC={roc_auc_score(y[lc], s[lc]):.3f}, "
          f"P@25={pk(y[lc], s[lc], 25):.2f}, base={y[lc].mean():.3f}")

    names = FEATS + list(mdl.named_steps["pre"].named_transformers_["cat"].get_feature_names_out(["size_class"]))
    coef = pd.Series(mdl.named_steps["m"].coef_[0], index=names).sort_values()
    print("\nCoefficients (standardised, + = more likely to be sold to a company):")
    print(coef.round(2).to_string())

    OUTPUTS.mkdir(exist_ok=True)
    res.to_csv(OUTPUTS / "sale_model_test_metrics.csv")
    coef.to_csv(OUTPUTS / "sale_model_coefficients.csv")

    # The model barely beats "cheapest first", so the deliverable is a transparent LIST, not a prediction.
    now = dataset(panel, ev, NOW, with_label=False)
    now = now[now["lower_cost"]].copy()
    now = now[~now["ParcelID"].isin(subsidized_parcels())]         # already income-restricted (LIHTC / HUD)
    inst = (r"UNIVERSITY|COLLEGE|CHURCH|HOUSING AUTHORITY|MINISTR|SCHOOL|COUNTY|CITY OF|REDEVELOPMENT|"
            r"SENIOR|\bTC\b|RESIDENCE|COMM PTNR|BEDFORD PINE|IMPERIAL HOUSING|CAPITOL (TOWERS|GATEWAY)")
    now = now[~now["Owner"].fillna("").str.upper().str.contains(inst, regex=True)]
    now = now.drop_duplicates(["street_address", "Owner"])
    company = ENTITY[:-3] + r"|PARTNERSHIP|LTD|L L C|ASSOC|PTNR|GROUP|COMPANY|\bCO\b|ENTERPRISES|MORTGAGE)\b"
    now["individual_owner"] = ~now["Owner"].fillna("").str.upper().str.contains(company, regex=True)
    now["near_transit_or_beltline"] = (now["km_to_marta"] <= 0.8) | (now["within_half_mile_beltline"] > 0)
    recent_sale = ev[ev["year"].between(NOW - 1, NOW) & ev["sale_to_entity"]]["ParcelID"]
    now["sold_to_company_2024_25"] = now["ParcelID"].isin(set(recent_sale))
    cols = ["street_address", "LivUnits", "size_class", "Owner", "tenure_years", "value_pct_in_size",
            "near_transit_or_beltline", "km_to_marta", "km_to_beltline", "n_parcels", "ParcelID", "lat", "lon"]

    # mom-and-pop scale: 5-49 units (larger "individual" records are usually condo or data artefacts)
    # open NOAH inventory: every lower-cost, unsubsidized 5+ unit property, with flags a buyer would filter on
    since = ev[ev["year"].between(NOW - 2, NOW) & ev["sale_to_entity"]]["ParcelID"]
    now["sold_to_company_2023_25"] = now["ParcelID"].isin(set(since))
    inv = now.sort_values(["LivUnits"], ascending=False)
    inv[["street_address", "LivUnits", "size_class", "Owner", "individual_owner", "tenure_years",
         "sold_to_company_2023_25", "value_pct_in_size", "near_transit_or_beltline", "km_to_marta",
         "km_to_beltline", "n_parcels", "ParcelID", "lat", "lon"]].to_csv(
        DATA_PROCESSED / "noah_inventory_2025.csv", index=False)
    print(pd.crosstab(inv["size_class"], inv["individual_owner"], values=inv["LivUnits"], aggfunc="sum")
          .rename(columns={True: "individual units", False: "company units"}).fillna(0).astype(int).to_string())

    outreach = now[now["individual_owner"] & (now["tenure_years"] >= 8) & (now["LivUnits"] <= 49)
                   & ~now["street_address"].str.contains("CONDO|APT", na=False)].sort_values(
        ["near_transit_or_beltline", "LivUnits"], ascending=False)
    outreach.insert(0, "rank", range(1, len(outreach) + 1))
    outreach[["rank"] + cols].to_csv(DATA_PROCESSED / "outreach_list_2025.csv", index=False)
    recent = now[now["sold_to_company_2024_25"]].sort_values("LivUnits", ascending=False)
    recent[cols].to_csv(DATA_PROCESSED / "recent_company_purchases_2024_25.csv", index=False)

    print(f"\nLower-cost 5-199 unit properties today (excl. LIHTC, institutions): {len(now)} "
          f"({int(now.LivUnits.sum()):,} units)")
    print(f"  Outreach list (individual/family owner, held 8+ years): {len(outreach)} properties, "
          f"{int(outreach.LivUnits.sum()):,} units; near MARTA/BeltLine: {int(outreach.near_transit_or_beltline.sum())}")
    print(f"  Already sold to a company in 2024-25: {len(recent)} properties, {int(recent.LivUnits.sum()):,} units")
    print(outreach[["rank", "street_address", "LivUnits", "tenure_years", "near_transit_or_beltline"]].head(12)
          .to_string(index=False))


def subsidized_parcels() -> set:
    """2025 parcel IDs that contain an income-restricted property: HUD LIHTC database (City of Atlanta)
    or HUD Multifamily Assisted properties (Section 8, 202, 811 ...). Cached after the first run."""
    import json
    import urllib.parse
    import urllib.request
    from config import DATA_RAW
    from parcels import SERVICES, query
    cache = DATA_RAW / "parcels" / "subsidized_parcel_ids_2025.json"
    if cache.exists():
        return set(json.loads(cache.read_text()))
    g = pd.read_csv(DATA_RAW / "lihtc" / "hud_lihtcpub_ga.csv", dtype=str)
    g = g[g["PLACE2020"].eq("4000")]
    pts = [(float(a), float(b)) for a, b in zip(g["LATITUDE"], g["LONGITUDE"])
           if isinstance(a, str) and isinstance(b, str)]
    mf = ("https://services.arcgis.com/VTyQ9soqVukalItT/arcgis/rest/services/"
          "MULTIFAMILY_PROPERTIES_ASSISTED/FeatureServer/0/query?")
    q = urllib.parse.urlencode({"where": "1=1", "geometry": "-84.56,33.64,-84.28,33.89",
                                "geometryType": "esriGeometryEnvelope", "inSR": 4326, "outSR": 4326,
                                "outFields": "PROPERTY_NAME_TEXT", "f": "json"})
    with urllib.request.urlopen(mf + q, timeout=60) as r:
        pts += [(f["geometry"]["y"], f["geometry"]["x"]) for f in json.load(r)["features"] if f.get("geometry")]
    ids = set()
    for la, lo in pts:
        d = query(SERVICES[NOW], {"geometry": f"{lo},{la}", "geometryType": "esriGeometryPoint", "inSR": 4326,
                                  "spatialRel": "esriSpatialRelIntersects", "outFields": "ParcelID",
                                  "returnGeometry": "false"})
        ids |= {f["attributes"]["ParcelID"].strip() for f in d["features"]}
    cache.write_text(json.dumps(sorted(ids)))
    return ids


if __name__ == "__main__":
    main()
