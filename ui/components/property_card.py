"""A card showing one listing."""

from collections.abc import Sequence

import streamlit as st

from data.listing import Listing, PropertyType
from utils.formatters import (
    NOT_AVAILABLE,
    format_area,
    format_facing,
    format_floor,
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
        if listing.description:
            st.markdown(listing.description)
        details = {
            "Area": format_area(listing.area_sqft),
            "Floor": format_floor(listing.floor),
            "Facing": format_facing(listing.facing),
            "Possession": format_possession(listing.possession, listing.possession_date),
            "Builder": listing.builder or NOT_AVAILABLE,
            "RERA ID": listing.rera_id or NOT_AVAILABLE,
        }
        if listing.property_type is not PropertyType.APARTMENT:
            del details["Floor"]  # Villas and plots aren't on a floor
        st.markdown("  \n".join(f"**{name}:** {value}" for name, value in details.items()))
        if listing.amenities:
            st.caption("Amenities: " + ", ".join(listing.amenities))
        if listing.is_sample:
            st.badge("Sample data", color="orange")
        st.link_button(
            "Directions",
            directions_url(listing.latitude, listing.longitude),
            icon=":material/directions:",
        )
