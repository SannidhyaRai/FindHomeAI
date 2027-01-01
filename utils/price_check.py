"""Judges a home's price against similar homes, and picks others to look at. No AI is involved.

Only prices are compared. Age, floor and amenities are not, so a high price isn't always wrong.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from statistics import median

from data.listing import Listing, PropertyType
from utils.geo import distance_km

MIN_SIMILAR = 3  # With fewer, one odd price could decide the verdict
SIZE_RANGE = 0.4  # Similar homes are within 40% of the size
MAX_SUGGESTIONS = 3

# The most a home can cost above similar homes, in percent.
BUY_UP_TO = 5
WAIT_UP_TO = 15


class Verdict(StrEnum):
    BUY = "BUY"
    WAIT = "WAIT"
    AVOID = "AVOID"


class SuggestionKind(StrEnum):
    FAIR = "fair"  # Similar homes that are fairly priced and cost less
    SMALLEST_GAP = "smallest_gap"  # None was fair, so this is the closest to it
    CLOSEST = "closest"  # No verdict, so nothing is said about their prices


@dataclass(frozen=True)
class Suggestion:
    home: Listing
    gap: int | None  # Percent above (or below, if negative) the same middle price
    bhk_change: int | None  # -1 means one bedroom fewer


@dataclass(frozen=True)
class PriceCheck:
    home: Listing
    verdict: Verdict | None  # None means "Not available"
    reason: str
    middle_rate: int | None = None  # The middle price per sq ft of the similar homes
    gap: int | None = None
    similar: tuple[Listing, ...] = ()
    suggestions: tuple[Suggestion, ...] = ()
    kind: SuggestionKind | None = None


def find_similar(home: Listing, listings: Sequence[Listing]) -> tuple[Listing, ...]:
    """Flats in the same locality and of about the same size, closest in size first."""
    if home.property_type is not PropertyType.APARTMENT or home.area_sqft is None:
        return ()
    similar = [
        other
        for other in listings
        if other.id != home.id
        and (other.city, other.locality) == (home.city, home.locality)
        and other.property_type is home.property_type
        and other.price is not None
        and other.area_sqft is not None
        and abs(other.area_sqft - home.area_sqft) <= SIZE_RANGE * home.area_sqft
    ]
    return tuple(sorted(similar, key=lambda other: abs(other.area_sqft - home.area_sqft)))


def check_price(home: Listing, listings: Sequence[Listing]) -> PriceCheck:
    similar = find_similar(home, listings)
    problem = _why_not(home, similar)
    if problem:
        suggestions = _closest(home, listings)
        kind = SuggestionKind.CLOSEST if suggestions else None
        return PriceCheck(home, None, problem, None, None, similar, suggestions, kind)

    middle = median(_rate(other) for other in similar)
    # Rounded first, so the verdict always matches the percentage people see.
    gap = _gap(home, middle)
    verdict = (
        Verdict.BUY if gap <= BUY_UP_TO else Verdict.WAIT if gap <= WAIT_UP_TO else Verdict.AVOID
    )
    suggestions, kind = (), None
    if verdict is not Verdict.BUY:
        suggestions, kind = _better_priced(home, similar, middle)
    reason = f"Priced {describe_gap(gap)} {len(similar)} similar homes in {home.locality}"
    return PriceCheck(home, verdict, reason, round(middle), gap, similar, suggestions, kind)


def describe_gap(gap: int) -> str:
    if gap == 0:
        return "about the same as"
    return f"{abs(gap)}% {'above' if gap > 0 else 'below'}"


def _why_not(home: Listing, similar: Sequence[Listing]) -> str | None:
    if home.property_type is not PropertyType.APARTMENT:
        return f"There are too few {home.property_type.value}s in each area to compare prices"
    if home.price is None:
        return "This home's price is not available"
    if home.area_sqft is None:
        return "This home's size is not available"
    if len(similar) < MIN_SIMILAR:
        found = ("No similar homes were", "Only 1 similar home was", "Only 2 similar homes were")
        return (
            f"{found[len(similar)]} found in {home.locality}, and a fair comparison needs at "
            f"least {MIN_SIMILAR}"
        )
    return None


def _better_priced(
    home: Listing, similar: Sequence[Listing], middle: float
) -> tuple[tuple[Suggestion, ...], SuggestionKind]:
    """Fairly priced homes that cost less. If there are none, the one with the smallest gap."""
    options = [_suggest(home, other, _gap(other, middle)) for other in similar]
    fair = [item for item in options if item.gap <= BUY_UP_TO and item.home.price < home.price]
    if fair:
        fair.sort(key=lambda item: item.bhk_change != 0)  # Keeps the closest sizes first
        return tuple(fair[:MAX_SUGGESTIONS]), SuggestionKind.FAIR
    return (min(options, key=lambda item: item.gap),), SuggestionKind.SMALLEST_GAP


def _closest(home: Listing, listings: Sequence[Listing]) -> tuple[Suggestion, ...]:
    """Homes of the same type with a price: the same locality first, then the nearest."""
    others = [
        other
        for other in listings
        if other.id != home.id
        and other.city == home.city
        and other.property_type is home.property_type
        and other.price is not None
    ]
    others.sort(
        key=lambda other: (
            other.locality != home.locality,
            other.bhk != home.bhk,
            distance_km((home.latitude, home.longitude), (other.latitude, other.longitude)),
        )
    )
    return tuple(_suggest(home, other, None) for other in others[:MAX_SUGGESTIONS])


def _suggest(home: Listing, other: Listing, gap: int | None) -> Suggestion:
    known = home.bhk is not None and other.bhk is not None
    return Suggestion(other, gap, other.bhk - home.bhk if known else None)


def _rate(home: Listing) -> float:
    return home.price / home.area_sqft


def _gap(home: Listing, middle: float) -> int:
    return round((_rate(home) / middle - 1) * 100)
