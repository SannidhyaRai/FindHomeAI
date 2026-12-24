import pytest

from data.listing import Possession, PropertyType
from utils.filters import ListingFilters, SortBy, filter_listings, sort_listings


@pytest.fixture
def homes(make_listing):
    return [
        make_listing(id="small", price=5_000_000, area_sqft=500, bhk=1, possession="ready"),
        make_listing(id="mid", price=10_000_000, area_sqft=1250, bhk=3, locality="Hebbal"),
        make_listing(
            id="large",
            price=30_000_000,
            area_sqft=2000,
            bhk=5,
            property_type="villa",
            possession="under_construction",
        ),
        make_listing(id="plot", price=8_000_000, area_sqft=None, bhk=None, property_type="plot"),
        make_listing(id="no-price", price=None, area_sqft=900, bhk=2),
    ]


def ids(listings):
    return [listing.id for listing in listings]


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({}, ["small", "mid", "large", "plot", "no-price"]),
        ({"bhk": {3}}, ["mid"]),
        ({"bhk": {1, 2}}, ["small", "no-price"]),
        ({"bhk": {4}}, ["large"]),  # 4 means "4 or more"
        ({"min_price": 10_000_000}, ["mid", "large"]),
        ({"max_price": 8_000_000}, ["small", "plot"]),
        # The original spec lost the maximum when both limits were set.
        ({"min_price": 6_000_000, "max_price": 10_000_000}, ["mid", "plot"]),
        ({"localities": {"Hebbal"}}, ["mid"]),
        ({"property_types": {PropertyType.VILLA, PropertyType.PLOT}}, ["large", "plot"]),
        ({"possession": Possession.READY}, ["small"]),
        ({"bhk": {3}, "localities": {"Whitefield"}}, []),
    ],
)
def test_filters(homes, filters, expected):
    assert ids(filter_listings(homes, ListingFilters(**filters))) == expected


@pytest.mark.parametrize(
    ("sort_by", "expected"),
    [
        (SortBy.PRICE_LOW, ["small", "plot", "mid", "large", "no-price"]),
        (SortBy.PRICE_HIGH, ["large", "mid", "plot", "small", "no-price"]),
        (SortBy.AREA_HIGH, ["large", "mid", "no-price", "small", "plot"]),
        (SortBy.RATE_LOW, ["mid", "small", "large", "plot", "no-price"]),
    ],
)
def test_sorting_puts_missing_values_last(homes, sort_by, expected):
    assert ids(sort_listings(homes, sort_by)) == expected
