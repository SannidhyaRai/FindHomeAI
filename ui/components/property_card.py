"""A card showing one listing."""

from collections.abc import Sequence

import streamlit as st

from data.listing import Listing
from utils.formatters import (
    NOT_AVAILABLE,
    format_area,
    format_home_type,
    format_possession,
    format_price,
    format_rate,
)
from utils.google_maps import directions_url


def render_property_card(listing: Listing, outside_request: Sequence[str] = ()) -> None:
    """Show a home. outside_request says how it differs from what the user asked Scout for."""
    with st.container(border=True):
        name, price = st.columns([3, 2])
        with name:
            st.markdown(f"**{listing.title}**")
            st.caption(f"{format_home_type(listing)} · {listing.locality}")
        with price:
            st.markdown(f"**{format_price(listing.price)}**")
            st.caption(format_rate(listing.price_per_sqft))

        if outside_request:
            st.badge(f"Outside your request: {', '.join(outside_request)}", color="blue")
        st.markdown(
            f"**Area:** {format_area(listing.area_sqft)}  \n"
            f"**Possession:** {format_possession(listing.possession, listing.possession_date)}  \n"
            f"**Builder:** {listing.builder or NOT_AVAILABLE}  \n"
            f"**RERA ID:** {listing.rera_id or NOT_AVAILABLE}"
        )
        if listing.amenities:
            st.caption("Amenities: " + ", ".join(listing.amenities))
        if listing.is_sample:
            st.badge("Sample data", color="orange")
        st.link_button(
            "Directions",
            directions_url(listing.latitude, listing.longitude),
            icon=":material/directions:",
        )
