"""Filtering and sorting listings."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum

from data.listing import Listing, Possession, PropertyType

# Choosing this BHK also includes anything larger.
BHK_AND_ABOVE = 4


class SortBy(StrEnum):
    PRICE_LOW = "Price: low to high"
    PRICE_HIGH = "Price: high to low"
    AREA_HIGH = "Area: largest first"
    RATE_LOW = "Price per sq ft: low to high"


@dataclass(frozen=True)
class ListingFilters:
    """An empty or None filter means "any".

    A listing that is missing a detail never matches a filter on that detail.
    """

    bhk: frozenset[int] = frozenset()
    min_price: int | None = None
    max_price: int | None = None
    localities: frozenset[str] = frozenset()
    property_types: frozenset[PropertyType] = frozenset()
    possession: Possession | None = None


def matches(listing: Listing, filters: ListingFilters) -> bool:
    if filters.bhk:
        if listing.bhk is None or min(listing.bhk, BHK_AND_ABOVE) not in filters.bhk:
            return False
    if filters.min_price is not None:
        if listing.price is None or listing.price < filters.min_price:
            return False
    if filters.max_price is not None:
        if listing.price is None or listing.price > filters.max_price:
            return False
    if filters.localities and listing.locality not in filters.localities:
        return False
    if filters.property_types and listing.property_type not in filters.property_types:
        return False
    if filters.possession is not None and listing.possession != filters.possession:
        return False
    return True


def filter_listings(listings: Iterable[Listing], filters: ListingFilters) -> list[Listing]:
    return [listing for listing in listings if matches(listing, filters)]


_SORT_RULES: dict[SortBy, tuple[Callable[[Listing], int | None], bool]] = {
    SortBy.PRICE_LOW: (lambda listing: listing.price, False),
    SortBy.PRICE_HIGH: (lambda listing: listing.price, True),
    SortBy.AREA_HIGH: (lambda listing: listing.area_sqft, True),
    SortBy.RATE_LOW: (lambda listing: listing.price_per_sqft, False),
}


def sort_listings(listings: Iterable[Listing], sort_by: SortBy) -> list[Listing]:
    """Sort listings, always putting those with a missing value last."""
    get_value, descending = _SORT_RULES[sort_by]
    known, unknown = [], []
    for listing in listings:
        (unknown if get_value(listing) is None else known).append(listing)
    return sorted(known, key=get_value, reverse=descending) + unknown
