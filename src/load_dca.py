"""Load Georgia DCA 9% LIHTC application/award list."""
import pandas as pd

from config import DATA_RAW, METRO_11


def load_dca_2024() -> pd.DataFrame:
    df = pd.read_excel(DATA_RAW / "ga_2024_9pct_awards.xlsx", header=1)
    df.columns = [str(c).strip() for c in df.columns]
    df = df[df["GA-ID"].notna()].copy()
    df["selected"] = df["Status"].str.startswith("Select")
    df["metro11"] = df["County"].isin(METRO_11)
    return df


if __name__ == "__main__":
    df = load_dca_2024()
    print(f"{len(df)} applications, {df['selected'].sum()} selected")
    print(df.groupby("metro11")["selected"].agg(["count", "sum"]))
