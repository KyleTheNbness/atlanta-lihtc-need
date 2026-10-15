"""Classify what happened to each baseline parcel between two snapshot years.

Outcomes (first match wins):
  id_gone        ParcelID not in end-year roll at all (merged / split / replatted) -> needs spatial check
  to_single      still exists but now < 2 living units (teardown-rebuild, conversion)
  units_down     fewer units than baseline
  units_up       more units (redevelopment / densification)
  value_jump     value per unit grew > 2x the size-class median growth (major renovation / rebuild)
  sold_entity    owner changed and new owner is a company-type entity
  sold_other     owner changed otherwise
  stable         none of the above

Usage:
    python src/transitions.py 2019 2024
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "ingest"))
from config import DATA_PROCESSED  # noqa: E402
from parcels import lookup_ids  # noqa: E402
from stock import ENTITY, flag_stock, load_panel  # noqa: E402


def classify(panel: pd.DataFrame, y0: int, y1: int) -> pd.DataFrame:
    base = flag_stock(panel, y0)
    end = panel[panel["year"] == y1].set_index("ParcelID")
    missing = sorted(set(base["ParcelID"]) - set(end.index))
    found = lookup_ids(y1, missing)  # parcels that fell below 2 units still exist in the full roll
    found = found.set_index("ParcelID") if not found.empty else found
    growth = (panel[panel["year"] == y1].groupby("size_class", observed=True)["value_per_unit"].median()
              / panel[panel["year"] == y0].groupby("size_class", observed=True)["value_per_unit"].median())

    out = []
    for r in base.itertuples(index=False):
        pid = r.ParcelID
        if pid in end.index:
            e = end.loc[pid]
            units1, owner1, vpu1 = e["LivUnits"], str(e["Owner"]), e["value_per_unit"]
        elif not isinstance(found, pd.DataFrame) or found.empty or pid not in found.index:
            out.append((pid, "id_gone", None)); continue
        else:
            e = found.loc[pid]
            units1, owner1 = e["LivUnits"], str(e["Owner"]).strip()
            vpu1 = e["TotAppr"] / max(e["LivUnits"], 1)
        rel = (vpu1 / r.value_per_unit) / growth[r.size_class] if r.value_per_unit > 0 else None
        if units1 < 2:
            o = "to_single"
        elif units1 < r.LivUnits:
            o = "units_down"
        elif units1 > r.LivUnits:
            o = "units_up"
        elif rel is not None and rel > 2:
            o = "value_jump"
        elif owner1.strip() != str(r.Owner).strip():
            o = "sold_entity" if pd.Series([owner1.upper()]).str.contains(ENTITY, regex=True)[0] else "sold_other"
        else:
            o = "stable"
        out.append((pid, o, rel))
    res = base.merge(pd.DataFrame(out, columns=["ParcelID", "outcome", "rel_value_growth"]), on="ParcelID")
    res["y0"], res["y1"] = y0, y1
    return res


if __name__ == "__main__":
    y0, y1 = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (2019, 2024)
    res = classify(load_panel(), y0, y1)
    res.to_csv(DATA_PROCESSED / f"transitions_{y0}_{y1}.csv.gz", index=False)
    t = pd.crosstab([res["size_class"], res["lower_cost"]], res["outcome"], normalize="index").round(3) * 100
    print(t.to_string())
    print(pd.crosstab(res["lower_cost"], res["outcome"], values=res["LivUnits"], aggfunc="sum").fillna(0).astype(int).to_string())
