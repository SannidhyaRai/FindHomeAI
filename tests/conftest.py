from datetime import date

import pytest

from data.listing import Listing


@pytest.fixture
def make_listing():
    """Build a valid listing, changing only the fields a test cares about."""

    def make(**changes) -> Listing:
        fields = {
            "id": "test-1",
            "title": "Test Home",
            "property_type": "apartment",
            "city": "bangalore",
            "locality": "Whitefield",
            "latitude": 12.97,
            "longitude": 77.75,
            "price": 10_000_000,
            "area_sqft": 1000,
            "bhk": 3,
            "source": "Test",
            "source_date": date(2026, 1, 1),
            "is_sample": True,
        }
        return Listing(**(fields | changes))

    return make
