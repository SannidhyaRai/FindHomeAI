"""Loads listings from files."""

import json
from pathlib import Path

from config.settings import SAMPLE_DATA_DIR
from data.listing import Listing


def load_listings(path: Path) -> list[Listing]:
    """Read and validate a listings file. Raises ValueError if anything is wrong."""
    content = json.loads(path.read_text(encoding="utf-8"))
    shared = {
        "source": content["source"],
        "source_date": content["source_date"],
        "is_sample": content["is_sample"],
    }
    listings = [Listing.model_validate({**item, **shared}) for item in content["listings"]]

    seen: set[str] = set()
    for listing in listings:
        if listing.id in seen:
            raise ValueError(f"duplicate listing id: {listing.id}")
        seen.add(listing.id)
    return listings


def load_sample_listings(city: str) -> list[Listing]:
    return load_listings(SAMPLE_DATA_DIR / f"{city}.json")
