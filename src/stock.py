"""Build the parcel x year panel and flag the lower-cost multi-unit rental stock (NOAH proxy).

There is no open building-level rent data, so "lower-cost" is defined relative to peers:
total appraised value per unit in the bottom half of its size class in the baseline year,
excluding tax-exempt parcels (public / nonprofit / already subsidized).

Usage:
    python src/stock.py
"""
from pathlib import Path
import sys

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import DATA_RAW, DATA_PROCESSED  # noqa: E402

SIZE_BINS = [1, 4, 19, 49, 199, 10**6]
SIZE_LABELS = ["2-4", "5-19", "20-49", "50-199", "200+"]
FOCUS_SIZES = ["2-4", "5-19", "20-49"]
ENTITY = r"\b(?:LLC|L\.L\.C|LP|L P|INC|CORP|HOLDINGS?|PROPERT(?:Y|IES)|INVEST|CAPITAL|PARTNERS|FUND|REIT|TRUST CO)\b"


def load_panel() -> pd.DataFrame:
    files = sorted((DATA_RAW / "parcels").glob("atl_multi_*.csv.gz"))
    df = pd.concat((pd.read_csv(f, dtype={"ParcelID": str, "LUCode": str, "TaxDist": str}) for f in files),
                   ignore_index=True)
    df["year"] = df["snapshot_year"]
    df["size_class"] = pd.cut(df["LivUnits"], SIZE_BINS, labels=SIZE_LABELS)
    df["value_per_unit"] = df["TotAppr"] / df["LivUnits"]
    df["impr_per_unit"] = df["ImprAppr"] / df["LivUnits"]
    df["land_share"] = df["LandAppr"] / df["TotAppr"].where(df["TotAppr"] > 0)
    df["exempt"] = df["ClassCode"].fillna("").str.startswith("E")
    df["owner_is_entity"] = df["Owner"].fillna("").str.upper().str.contains(ENTITY, regex=True)
    return df


def flag_stock(panel: pd.DataFrame, base_year: int, sizes=None) -> pd.DataFrame:
    b = panel[(panel["year"] == base_year)
              & panel["size_class"].isin(sizes or FOCUS_SIZES)
              & ~panel["exempt"]
              & (panel["ImprAppr"] > 0)].copy()
    med = b.groupby("size_class", observed=True)["value_per_unit"].transform("median")
    b["lower_cost"] = b["value_per_unit"] <= med
    return b


def main() -> None:
    panel = load_panel()
    out = DATA_PROCESSED / "parcel_panel.csv.gz"
    panel.to_csv(out, index=False)
    print(f"panel: {len(panel):,} parcel-years, {panel['ParcelID'].nunique():,} parcels -> {out.name}")
    stock = flag_stock(panel, 2019)
    stock.to_csv(DATA_PROCESSED / "stock_2019.csv.gz", index=False)
    print(stock.groupby(["size_class", "lower_cost"], observed=True)
          .agg(parcels=("ParcelID", "size"), units=("LivUnits", "sum")))


if __name__ == "__main__":
    main()
