"""Download ACS 5-year tables (table-based summary file, no API key needed) for Fulton County tracts,
plus 2020 tract polygons from TIGERweb.

Tables: B25063 (gross rent distribution), B25064 (median gross rent).
Years: 2021 (2017-2021) and 2024 (2020-2024) — both on 2020 tract boundaries.

Usage:
    python src/ingest/acs.py
"""
import json
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import DATA_RAW  # noqa: E402

OUT = DATA_RAW / "acs"
SF = "https://www2.census.gov/programs-surveys/acs/summary_file/{y}/table-based-SF/data/5YRData/acsdt5y{y}-{t}.dat"
TIGER = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/tigerWMS_ACS2024/MapServer/8/query"


def table(y: int, t: str) -> Path:
    out = OUT / f"acs5_{y}_{t}_fulton_tracts.psv"
    if not out.exists():
        cmd = f"curl -s '{SF.format(y=y, t=t)}' | awk -F'|' 'NR==1 || $1 ~ /^1400000US13121/' > '{out}'"
        subprocess.run(cmd, shell=True, check=True)
    return out


def tracts() -> Path:
    out = OUT / "fulton_tracts_2020.geojson"
    if not out.exists():
        q = urllib.parse.urlencode({"where": "STATE='13' AND COUNTY='121'", "outFields": "GEOID",
                                    "outSR": 4326, "f": "geojson"})
        with urllib.request.urlopen(f"{TIGER}?{q}", timeout=120) as r:
            out.write_text(r.read().decode())
    return out


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for y in (2021, 2024):
        for t in ("b25063", "b25064"):
            print(table(y, t))
    p = tracts()
    print(p, len(json.loads(p.read_text())["features"]), "tracts")
