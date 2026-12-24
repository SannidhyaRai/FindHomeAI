"""App-wide settings and constants."""

from pathlib import Path

APP_NAME = "FindHome AI"
SAMPLE_DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "sample"

CITIES = {
    "bangalore": {"name": "Bangalore", "center": (12.9716, 77.5946), "zoom": 11},
}
DEFAULT_CITY = "bangalore"

LAKH = 100_000
CRORE = 100 * LAKH

# Steps on the price slider. The first and last steps mean "no limit".
PRICE_STEPS = (
    0,
    50 * LAKH,
    75 * LAKH,
    1 * CRORE,
    125 * LAKH,
    150 * LAKH,
    2 * CRORE,
    250 * LAKH,
    3 * CRORE,
    4 * CRORE,
    5 * CRORE,
)
