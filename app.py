"""FindHome AI: Streamlit entry point."""

import streamlit as st

from agents.tools.homes import outside_request
from config.settings import APP_NAME, CITIES, DEFAULT_CITY
from data.listing import Listing
from data.loader import load_sample_listings
from ui.components.filter_panel import render_filters
from ui.components.map_view import render_map
from ui.components.property_card import render_property_card
from ui.components.scout_chat import render_scout_bar, render_scout_chat, show_filter_results
from utils.filters import filter_listings, sort_listings


@st.cache_data
def get_listings(city: str) -> list[Listing]:
    return load_sample_listings(city)


def main() -> None:
    st.set_page_config(page_title=APP_NAME, page_icon="🏠", layout="wide")
    city = CITIES[DEFAULT_CITY]
    listings = get_listings(DEFAULT_CITY)

    st.title(APP_NAME)
    st.write(f"Homes for sale in {city['name']}")
    if any(listing.is_sample for listing in listings):
        st.warning(
            "**Sample data.** These homes, projects and builders are invented. "
            "The localities are real, and prices are based on typical asking prices.",
            icon="⚠️",
        )

    render_scout_chat(listings, DEFAULT_CITY, city["name"])
    filters, sort_by = render_filters(listings, on_change=show_filter_results)
    scout = st.session_state.get("scout_results")
    if scout is None:
        results = sort_listings(filter_listings(listings, filters), sort_by)
    else:
        results = list(scout.listings)
        render_scout_bar(scout)

    cards_column, map_column = st.columns(2, gap="large")
    with cards_column:
        st.subheader(f"{len(results)} of {len(listings)} homes")
        if not results:
            st.info("No homes match. Try a wider price range or more localities.")
        with st.container(height=600, border=False):
            for listing in results:
                notes = outside_request(listing, scout.request) if scout else ()
                render_property_card(listing, notes)
    with map_column:
        st.subheader("Map")
        render_map(results, city["center"], city["zoom"])


main()
