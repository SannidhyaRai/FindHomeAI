"""Formatting values for display."""

from datetime import date

from config.settings import CRORE, LAKH
from data.listing import Listing, Possession, PropertyType

NOT_AVAILABLE = "Not available"


def format_indian_number(value: int) -> str:
    """Add commas the Indian way: 1234567 becomes 12,34,567."""
    digits = str(abs(value))
    head, tail = digits[:-3], digits[-3:]
    groups = [tail]
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return ("-" if value < 0 else "") + ",".join(groups)


def format_price(amount: int | None) -> str:
    if amount is None:
        return "Price on request"
    # Compare the rounded value, so 99,99,999 is ₹1.00 Crore and not ₹100.00 Lakh.
    if round(amount / LAKH, 2) >= 100:
        return f"₹{amount / CRORE:.2f} Crore"
    if amount >= LAKH:
        return f"₹{amount / LAKH:.2f} Lakh"
    return f"₹{format_indian_number(amount)}"


def format_area(area_sqft: int | None) -> str:
    return NOT_AVAILABLE if area_sqft is None else f"{format_indian_number(area_sqft)} sq ft"


def format_rate(price_per_sqft: int | None) -> str:
    if price_per_sqft is None:
        return NOT_AVAILABLE
    return f"₹{format_indian_number(price_per_sqft)} per sq ft"


def format_home_type(listing: Listing) -> str:
    name = listing.property_type.value.capitalize()
    if listing.property_type is PropertyType.PLOT:
        return name
    return f"{listing.bhk} BHK {name}" if listing.bhk else f"{name} (BHK not available)"


def format_floor(floor: int | None) -> str:
    """Name a floor: 0 becomes Ground, 2 becomes 2nd and 11 becomes 11th."""
    if floor is None:
        return NOT_AVAILABLE
    if floor == 0:
        return "Ground"
    ending = "th" if 11 <= floor % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(floor % 10, "th")
    return f"{floor}{ending}"


def format_facing(facing: str | None) -> str:
    return NOT_AVAILABLE if facing is None else facing.capitalize()


def format_possession(possession: Possession | None, expected: date | None) -> str:
    if possession is None:
        return NOT_AVAILABLE
    if possession is Possession.READY:
        return "Ready to move"
    when = expected.strftime("%b %Y") if expected else "date not available"
    return f"Under construction ({when})"
