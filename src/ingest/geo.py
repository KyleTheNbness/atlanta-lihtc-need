"""Download static location layers: MARTA rail stations and the Atlanta BeltLine corridor line.

Usage:
    python src/ingest/geo.py
"""
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import DATA_RAW  # noqa: E402

LAYERS = {
    "marta_rail_stations": "https://services5.arcgis.com/5RxyIIJ9boPdptdo/arcgis/rest/services/"
                           "Official_MARTA_Rail_Stations_2021/FeatureServer/0",
    "beltline_corridor": "https://services1.arcgis.com/2delBzhixET903gV/arcgis/rest/services/"
                         "Atlanta_BeltLine_Corridor_(line)/FeatureServer/0",
}


def download(name: str, url: str) -> Path:
    q = urllib.parse.urlencode({"where": "1=1", "outFields": "*", "outSR": 4326, "f": "geojson"})
    out = DATA_RAW / "geo" / f"{name}.geojson"
    out.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(f"{url}/query?{q}", timeout=60) as r:
        data = json.load(r)
    out.write_text(json.dumps(data))
    print(f"{name}: {len(data['features'])} features -> {out.name}")
    return out


if __name__ == "__main__":
    for n, u in LAYERS.items():
        download(n, u)
