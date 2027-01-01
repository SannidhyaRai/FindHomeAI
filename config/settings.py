"""App-wide settings and constants."""

import os
from pathlib import Path

from dotenv import load_dotenv

APP_NAME = "FindHome AI"
PROJECT_DIR = Path(__file__).resolve().parent.parent
SAMPLE_DATA_DIR = PROJECT_DIR / "data" / "sample"
PLACES_DIR = PROJECT_DIR / "data" / "places"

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

# Embeddings
EMBEDDING_MODEL = "gemini-embedding-2"
EMBEDDING_SIZE = 768
GUIDES_DIR = PROJECT_DIR / "data" / "guides"
INDEX_FILE = PROJECT_DIR / "data" / "index" / "embeddings.npz"

# Agents
CHAT_MODEL = "gemini-3.5-flash-lite"
BACKUP_MODEL = "gemini-3.1-flash-lite"  # Has its own free quota
MAX_AI_CALLS = 4  # For one question, including failed calls
MAX_QUESTION_LENGTH = 500
MAX_QUESTIONS = 10  # For one visit, so the free quota is shared fairly
ANSWER_CACHE_SECONDS = 24 * 60 * 60
ANSWER_CACHE_SIZE = 500

# Scout may widen a search that finds fewer homes than this.
MIN_MATCHES = 3
MAX_PRICE_STRETCH = 1.2  # At most 20% over the user's budget
NEARBY_KM = 8


def get_google_api_key() -> str | None:
    """Read the key from .env locally, or from Streamlit's secrets when live."""
    load_dotenv(PROJECT_DIR / ".env")
    return os.environ.get("GOOGLE_API_KEY") or None
