"""Checks that the invented sample homes are realistic."""

import json

import pytest

from config.settings import SAMPLE_DATA_DIR
from data.listing import Listing, PropertyType
from data.loader import load_sample_listings
from utils.geo import distance_km

LOCALITIES = json.loads(
    (SAMPLE_DATA_DIR / "bangalore_prices.json").read_text(encoding="utf-8")
)["localities"]

# Square feet by BHK. Flats use the super built-up area.
FLAT_SIZES = {1: (500, 750), 2: (900, 1350), 3: (1250, 2000), 4: (2000, 3200)}
VILLA_SIZES = {3: (1800, 3000), 4: (2500, 4500), 5: (3500, 6000)}
PLOT_SIZE = (600, 4000)

VILLA_PREMIUM = 1.45  # Most a villa may cost per sq ft, compared with a typical flat nearby
MAX_KM_FROM_CENTER = 2.5


def price_range(listing: Listing) -> tuple[float, float]:
    """Realistic rupees per sq ft for this kind of home in its locality."""
    locality = LOCALITIES[listing.locality]
    if listing.property_type is PropertyType.PLOT:
        prices = locality["plot_price_per_sqft"]
        return prices["low"], prices["high"]
    prices = locality["flat_price_per_sqft"]
    if listing.property_type is PropertyType.VILLA:
        return prices["low"], prices["typical"] * VILLA_PREMIUM
    return prices["low"], prices["high"]


def size_range(listing: Listing) -> tuple[int, int]:
    if listing.property_type is PropertyType.PLOT:
        return PLOT_SIZE
    sizes = VILLA_SIZES if listing.property_type is PropertyType.VILLA else FLAT_SIZES
    return sizes[listing.bhk]


def find_problems(listing: Listing) -> list[str]:
    problems = []
    if listing.price_per_sqft is not None:
        low, high = price_range(listing)
        if not low <= listing.price_per_sqft <= high:
            problems.append(f"{listing.price_per_sqft} per sq ft is outside {low}-{high:.0f}")
    if listing.area_sqft is not None:
        low, high = size_range(listing)
        if not low <= listing.area_sqft <= high:
            problems.append(f"{listing.area_sqft} sq ft is outside {low}-{high}")
    center = tuple(LOCALITIES[listing.locality]["center"])
    distance = distance_km((listing.latitude, listing.longitude), center)
    if distance > MAX_KM_FROM_CENTER:
        problems.append(f"pin is {distance:.1f} km from {listing.locality}")
    return problems


@pytest.mark.parametrize("listing", load_sample_listings("bangalore"), ids=lambda home: home.id)
def test_sample_home_is_realistic(listing):
    assert find_problems(listing) == []


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"price": 40_000_000}, "per sq ft"),
        ({"price": 5_000_000}, "per sq ft"),
        ({"price": None, "area_sqft": 400}, "sq ft is outside"),
        ({"latitude": 13.1007, "longitude": 77.5963}, "pin is"),
    ],
)
def test_unrealistic_home_is_caught(make_listing, changes, problem):
    good = {
        "property_type": "apartment",
        "locality": "Whitefield",
        "latitude": 12.9696,
        "longitude": 77.7497,
        "price": 18_000_000,
        "area_sqft": 1500,
        "bhk": 3,
    }
    assert find_problems(make_listing(**good)) == []
    problems = find_problems(make_listing(**(good | changes)))
    assert len(problems) == 1 and problem in problems[0]
