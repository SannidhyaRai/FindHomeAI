import json

import pytest
from pydantic import ValidationError

from config.settings import CITIES
from data.loader import load_listings, load_sample_listings


@pytest.mark.parametrize(
    "changes",
    [
        {"title": "  "},
        {"price": 0},
        {"price": 99_999},
        {"area_sqft": 99},
        {"bhk": 0},
        {"latitude": 77.75, "longitude": 12.97},  # Swapped
        {"property_type": "castle"},
        {"possession": "soon"},
        {"property_type": "plot", "bhk": 3},
        {"unknown_field": 1},
    ],
)
def test_bad_listing_is_rejected(make_listing, changes):
    with pytest.raises(ValidationError):
        make_listing(**changes)


def test_optional_details_can_be_missing(make_listing):
    listing = make_listing(price=None, area_sqft=None, bhk=None)
    assert listing.price_per_sqft is None


def test_price_per_sqft(make_listing):
    assert make_listing(price=9_200_000, area_sqft=1450).price_per_sqft == 6345


def test_duplicate_ids_are_rejected(tmp_path, make_listing):
    shared = {"source", "source_date", "is_sample"}
    item = make_listing().model_dump(mode="json", exclude=shared)
    content = {
        "source": "Test",
        "source_date": "2026-01-01",
        "is_sample": True,
        "listings": [item, item],
    }
    path = tmp_path / "listings.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        load_listings(path)


def test_sample_data_is_usable():
    listings = load_sample_listings("bangalore")
    assert len(listings) >= 30
    assert 6 <= len({listing.locality for listing in listings}) <= 8
    assert all(listing.is_sample for listing in listings)
    assert any(listing.price is None for listing in listings)
    assert any(listing.area_sqft is None for listing in listings)

    center_lat, center_lng = CITIES["bangalore"]["center"]
    for listing in listings:
        assert abs(listing.latitude - center_lat) < 0.25, listing.id
        assert abs(listing.longitude - center_lng) < 0.25, listing.id
        if listing.price_per_sqft is not None:
            assert 6_000 <= listing.price_per_sqft <= 22_000, listing.id
        if listing.rera_id is not None:
            assert listing.rera_id.startswith("SAMPLE-"), listing.id
