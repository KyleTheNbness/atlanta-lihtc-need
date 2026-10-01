"""Shared paths and constants."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_RAW = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
OUTPUTS = ROOT / "outputs"

# Atlanta Regional Commission "Metro 11" counties
METRO_11 = [
    "Cherokee", "Clayton", "Cobb", "DeKalb", "Douglas", "Fayette",
    "Forsyth", "Fulton", "Gwinnett", "Henry", "Rockdale",
]
