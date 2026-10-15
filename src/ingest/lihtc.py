"""HUD LIHTC public database (all projects placed in service), Georgia rows only.

Source: https://www.huduser.gov/lihtc/lihtcpub.zip  (HUD blocks requests without a browser-like
User-Agent, so we send one). The zip contains LIHTCPUB.xlsx; pandas needs the 'calamine' engine
(pip install python-calamine) because openpyxl fails on this file.

Key fields: PROJECT, LI_UNITS, YR_PIS (year placed in service), TYPE (1=new construction,
2=acquisition & rehab, 3=both), CREDIT (1=4%, 2=9%, 3=both, 4=TCAP/TCEP), PLACE2020 ('4000' = Atlanta city),
FIPS2020 (tract GEOID; starts with 13121 for Fulton). 8888/9999 = missing.

Usage:
    python src/ingest/lihtc.py
"""
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import DATA_RAW  # noqa: E402

URL = "https://www.huduser.gov/lihtc/lihtcpub.zip"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0 Safari/537.36"
OUT = DATA_RAW / "lihtc" / "hud_lihtcpub_ga.csv"


def main() -> None:
    req = urllib.request.Request(URL, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=180) as r:
        z = zipfile.ZipFile(io.BytesIO(r.read()))
    df = pd.read_excel(io.BytesIO(z.read("LIHTCPUB.xlsx")), dtype=str, engine="calamine")
    df.columns = [c.upper() for c in df.columns]
    ga = df[df["PROJ_ST"].str.upper().eq("GA")]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    ga.to_csv(OUT, index=False)
    print(f"{len(ga):,} Georgia LIHTC projects -> {OUT}")


if __name__ == "__main__":
    main()
