"""Step 5: train on 2017 features -> 2017-2021 losses, test on 2021 features -> 2021-2025 losses.
Then score the current stock (2025 features) for 2025-2029 risk.

Usage:
    python src/model.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.impute import SimpleImputer

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import DATA_PROCESSED, OUTPUTS  # noqa: E402

# Only scale-free features: absolute dollar values drift with the market between windows.
NUM = ["value_pct_in_size", "impr_pct_in_size", "land_share", "LivUnits",
       "owner_portfolio", "rel_value_growth_recent", "land_share_change",
       "rel_nbhd_value_growth", "nbhd_recent_multi_loss", "nbhd_entity_share",
       "km_to_marta", "km_to_beltline"]
BIN = ["owner_is_entity", "out_of_state_owner", "owner_changed_recent", "within_half_mile_beltline"]
CAT = ["size_class"]
FEATS = NUM + BIN + CAT
KS = [25, 50, 100, 200]
# Final model: a small, transparent logistic scorecard on features that were stable across windows.
SCORECARD = ["value_pct_in_size", "impr_pct_in_size", "owner_changed_recent", "owner_is_entity",
             "within_half_mile_beltline", "km_to_marta"]


SIZE_BINS = [1, 4, 19, 10**6]
SIZE_LABELS = ["2-4", "5-19", "20+"]


def to_properties(f: pd.DataFrame) -> pd.DataFrame:
    """Collapse parcels to properties (a complex split into many lots counts once).
    Numeric features: unit-weighted mean; flags: max; loss: >= half of units lost."""
    w = f["LivUnits"]
    agg = {c: (f[c] * w).groupby(f["property_id"]).sum() / w.groupby(f["property_id"]).sum()
           for c in NUM if c != "LivUnits"}
    out = pd.DataFrame(agg)
    out["LivUnits"] = w.groupby(f["property_id"]).sum()
    for c in BIN:
        out[c] = f.groupby("property_id")[c].max()
    first = f.groupby("property_id")[["Owner", "street_address", "NbrHood", "lat", "lon", "ParcelID"]].first()
    out = out.join(first)
    out["n_parcels"] = f.groupby("property_id").size()
    if "loss" in f:
        lost_units = (f["loss"].astype(float) * w).groupby(f["property_id"]).sum()
        out["units_lost"] = lost_units
        out["loss"] = (lost_units / out["LivUnits"] >= 0.5).astype(int)
    out["size_class"] = pd.cut(out["LivUnits"], SIZE_BINS, labels=SIZE_LABELS).astype(str)
    return out.reset_index()


def load(t: int, y1: int | None = None) -> pd.DataFrame:
    f = pd.read_csv(DATA_PROCESSED / f"features_{t}.csv.gz", dtype={"ParcelID": str})
    if y1:
        lab = pd.read_csv(DATA_PROCESSED / f"labels_{t}_{y1}.csv.gz", dtype={"ParcelID": str})
        f = f.merge(lab[["ParcelID", "loss"]], on="ParcelID")
    for c in BIN:
        f[c] = f[c].astype(float)
    f["rel_value_growth_recent"] = f["rel_value_growth_recent"].clip(0, 5)
    f["rel_nbhd_value_growth"] = f["rel_nbhd_value_growth"].clip(0, 5)
    return to_properties(f)


def logistic(cols, C=0.5, balanced=False):
    pre = ColumnTransformer([
        ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), cols),
        ("cat", OneHotEncoder(handle_unknown="ignore"), CAT)])
    return Pipeline([("pre", pre), ("m", LogisticRegression(C=C, max_iter=3000,
                                                             class_weight="balanced" if balanced else None))])


def gbm(cols):
    pre = ColumnTransformer([("num", SimpleImputer(strategy="median"), cols),
                             ("cat", OneHotEncoder(handle_unknown="ignore"), CAT)])
    return Pipeline([("pre", pre), ("m", HistGradientBoostingClassifier(
        max_depth=3, learning_rate=0.05, max_iter=300, l2_regularization=1.0, random_state=0))])


def precision_at_k(y, score, k):
    return y[np.argsort(-score)[:k]].mean()


def evaluate(name, y, score) -> dict:
    r = {"model": name, "AUC": roc_auc_score(y, score), "PR_AUC": average_precision_score(y, score),
         "base_rate": y.mean()}
    for k in KS:
        r[f"P@{k}"] = precision_at_k(y, score, k)
    return r


def units_captured(df, score, k):
    idx = np.argsort(-score)[:k]
    return int(df.iloc[idx]["units_lost"].sum()), int(df.iloc[idx]["LivUnits"].sum())


def main() -> None:
    train, test = load(2017, 2021), load(2021, 2025)
    ytr, yte = train["loss"].values, test["loss"].values
    print(f"train properties={len(train):,} losses={ytr.sum()} | test properties={len(test):,} losses={yte.sum()}")

    cands = {
        "baseline: cheapest first": None,
        "scorecard logistic (6 feats)": logistic(SCORECARD + []),
        "full logistic (all feats)": logistic(NUM + BIN, balanced=True),
        "gradient boosting (all feats)": gbm(NUM + BIN),
    }
    rows, scores = [], {}
    for name, pipe in cands.items():
        if pipe is None:
            s = -test["value_pct_in_size"].values
        else:
            cols = list(pipe.named_steps["pre"].transformers[0][2]) + CAT
            pipe.fit(train[cols], ytr)
            s = pipe.predict_proba(test[cols])[:, 1]
        scores[name] = s
        rows.append(evaluate(name, yte, s))
    res = pd.DataFrame(rows).set_index("model")
    print("\nTEST, property level (features 2021 -> losses 2021-2025)")
    print(res.round(3).to_string())

    # what a buyer cares about: lost units caught in the top-k list
    rng = np.random.default_rng(0)
    tot_lost, tot_units = int(test["units_lost"].sum()), int(test["LivUnits"].sum())
    ul = []
    for k in [50, 100, 200]:
        r = {"k": k, "random": round(np.mean([units_captured(test, rng.random(len(test)), k)[0] for _ in range(200)]), 1),
             "cheapest first": units_captured(test, -test["value_pct_in_size"].values, k)[0],
             "scorecard: expected units lost": units_captured(
                 test, scores["scorecard logistic (6 feats)"] * test["LivUnits"].values, k)[0],
             "units in list (scorecard)": units_captured(
                 test, scores["scorecard logistic (6 feats)"] * test["LivUnits"].values, k)[1]}
        ul.append(r)
    ul = pd.DataFrame(ul).set_index("k")
    print(f"\nLost units caught in top-k properties (test: {tot_lost:,} units lost out of {tot_units:,}):")
    print(ul.to_string())

    sc = cands["scorecard logistic (6 feats)"]
    names = SCORECARD + list(sc.named_steps["pre"].named_transformers_["cat"].get_feature_names_out(CAT))
    coef = pd.Series(sc.named_steps["m"].coef_[0], index=names).sort_values()
    print("\nScorecard coefficients (standardized; + = higher risk):")
    print(coef.round(2).to_string())

    OUTPUTS.mkdir(exist_ok=True)
    res.to_csv(OUTPUTS / "model_test_metrics.csv")
    ul.to_csv(OUTPUTS / "model_units_captured.csv")
    coef.to_csv(OUTPUTS / "scorecard_coefficients.csv")

    # score today's stock: refit on both windows, then rescale to the latest window's base rate
    both = pd.concat([train, test], ignore_index=True)
    final = logistic(SCORECARD).fit(both[SCORECARD + CAT], both["loss"])
    cur = load(2025)
    p = final.predict_proba(cur[SCORECARD + CAT])[:, 1]
    odds = p / (1 - p) * (yte.mean() / (1 - yte.mean())) / (both["loss"].mean() / (1 - both["loss"].mean()))
    cur["risk_4yr"] = odds / (1 + odds)
    cur["expected_units_lost"] = cur["risk_4yr"] * cur["LivUnits"]
    cur = cur.sort_values("expected_units_lost", ascending=False)
    cur.to_csv(DATA_PROCESSED / "risk_scores_2025.csv.gz", index=False)
    print(f"\nScored {len(cur):,} current properties (2025 -> ~2029) -> risk_scores_2025.csv.gz")
    print(cur[["street_address", "LivUnits", "size_class", "risk_4yr", "expected_units_lost"]].head(10).round(3).to_string())


if __name__ == "__main__":
    main()
