from datetime import date

import pytest

from data.listing import Possession
from utils.formatters import (
    format_area,
    format_facing,
    format_floor,
    format_home_type,
    format_indian_number,
    format_possession,
    format_price,
    format_rate,
)
from utils.google_maps import directions_url


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        (None, "Price on request"),
        (92_000, "₹92,000"),
        (100_000, "₹1.00 Lakh"),
        (7_500_000, "₹75.00 Lakh"),
        (9_999_999, "₹1.00 Crore"),  # Not ₹100.00 Lakh
        (10_000_000, "₹1.00 Crore"),
        (15_500_000, "₹1.55 Crore"),
    ],
)
def test_format_price(amount, expected):
    assert format_price(amount) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0, "0"), (999, "999"), (1_000, "1,000"), (123_456, "1,23,456"), (12_345_678, "1,23,45,678")],
)
def test_format_indian_number(value, expected):
    assert format_indian_number(value) == expected


def test_missing_values_are_not_available():
    assert format_area(None) == "Not available"
    assert format_rate(None) == "Not available"
    assert format_possession(None, None) == "Not available"
    assert format_floor(None) == "Not available"
    assert format_facing(None) == "Not available"


@pytest.mark.parametrize(
    ("floor", "expected"),
    [(0, "Ground"), (1, "1st"), (2, "2nd"), (3, "3rd"), (4, "4th"), (11, "11th"), (21, "21st")],
)
def test_format_floor(floor, expected):
    assert format_floor(floor) == expected


def test_format_facing():
    assert format_facing("north-east") == "North-east"


def test_format_home_type(make_listing):
    assert format_home_type(make_listing()) == "3 BHK Apartment"
    assert format_home_type(make_listing(property_type="plot", bhk=None)) == "Plot"
    assert format_home_type(make_listing(bhk=None)) == "Apartment (BHK not available)"


def test_format_possession():
    assert format_possession(Possession.READY, None) == "Ready to move"
    under_construction = Possession.UNDER_CONSTRUCTION
    assert format_possession(under_construction, date(2027, 6, 1)) == "Under construction (Jun 2027)"
    assert format_possession(under_construction, None) == "Under construction (date not available)"


def test_directions_url():
    assert directions_url(12.97, 77.75) == (
        "https://www.google.com/maps/dir/?api=1&destination=12.97%2C77.75"
    )
