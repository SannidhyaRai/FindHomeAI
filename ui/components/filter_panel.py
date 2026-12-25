"""Sidebar filters."""

from collections.abc import Callable

import streamlit as st

from config.settings import PRICE_STEPS
from data.listing import Listing, Possession, PropertyType
from utils.filters import BHK_AND_ABOVE, ListingFilters, SortBy
from utils.formatters import format_price

_POSSESSION_LABELS = {
    None: "Any",
    Possession.READY: "Ready to move",
    Possession.UNDER_CONSTRUCTION: "Under construction",
}


def _price_label(price: int) -> str:
    if price == PRICE_STEPS[0]:
        return "No minimum"
    if price == PRICE_STEPS[-1]:
        return "No maximum"
    return format_price(price)


def render_filters(
    listings: list[Listing], on_change: Callable[[], None] | None = None
) -> tuple[ListingFilters, SortBy]:
    with st.sidebar:
        st.header("Filters")
        bhk = st.multiselect(
            "BHK",
            options=range(1, BHK_AND_ABOVE + 1),
            format_func=lambda n: f"{n}+" if n == BHK_AND_ABOVE else str(n),
            placeholder="Any",
            key="bhk",
            on_change=on_change,
        )
        low, high = st.select_slider(
            "Price",
            options=PRICE_STEPS,
            value=(PRICE_STEPS[0], PRICE_STEPS[-1]),
            format_func=_price_label,
            help="Homes without a listed price are hidden when you set a price limit.",
            key="price",
            on_change=on_change,
        )
        localities = st.multiselect(
            "Locality",
            options=sorted({listing.locality for listing in listings}),
            placeholder="Any",
            key="localities",
            on_change=on_change,
        )
        property_types = st.multiselect(
            "Property type",
            options=list(PropertyType),
            format_func=lambda kind: kind.value.capitalize(),
            placeholder="Any",
            key="property_types",
            on_change=on_change,
        )
        possession = st.radio(
            "Possession",
            options=list(_POSSESSION_LABELS),
            format_func=_POSSESSION_LABELS.get,
            key="possession",
            on_change=on_change,
        )
        st.divider()
        sort_by = st.selectbox(
            "Sort by",
            options=list(SortBy),
            format_func=lambda sort: sort.value,
            key="sort_by",
            on_change=on_change,
        )

    filters = ListingFilters(
        bhk=frozenset(bhk),
        min_price=None if low == PRICE_STEPS[0] else low,
        max_price=None if high == PRICE_STEPS[-1] else high,
        localities=frozenset(localities),
        property_types=frozenset(property_types),
        possession=possession,
    )
    return filters, sort_by
