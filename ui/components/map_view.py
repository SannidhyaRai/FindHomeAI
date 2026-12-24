"""Map with a pin for each listing."""

from html import escape

import folium
from streamlit_folium import st_folium

from data.listing import Listing
from utils.formatters import format_area, format_home_type, format_price
from utils.google_maps import directions_url

# Drawn inline because Leaflet's default pin image can fail to load on first view.
_PIN_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="28" height="38" viewBox="0 0 28 38">'
    '<path d="M14 1C6.8 1 1 6.8 1 14c0 9.5 13 23 13 23s13-13.5 13-23C27 6.8 21.2 1 14 1z" '
    'fill="#c2410c" stroke="#ffffff" stroke-width="2"/>'
    '<circle cx="14" cy="14" r="5" fill="#ffffff"/></svg>'
)


def _pin() -> folium.DivIcon:
    return folium.DivIcon(
        html=_PIN_SVG,
        icon_size=(28, 38),
        icon_anchor=(14, 37),
        popup_anchor=(0, -34),
        class_name="home-pin",
    )


def _popup_html(listing: Listing) -> str:
    # Escape everything that comes from the data, because this is raw HTML.
    sample = "<br><i>Sample data</i>" if listing.is_sample else ""
    link = escape(directions_url(listing.latitude, listing.longitude))
    return (
        f"<b>{escape(listing.title)}</b><br>"
        f"{escape(format_price(listing.price))}<br>"
        f"{escape(format_home_type(listing))}, {escape(format_area(listing.area_sqft))}<br>"
        f"{escape(listing.locality)}{sample}<br>"
        f'<a href="{link}" target="_blank" rel="noopener">Directions</a>'
    )


def build_map(listings: list[Listing], center: tuple[float, float], zoom: int) -> folium.Map:
    city_map = folium.Map(location=center, zoom_start=zoom)
    for listing in listings:
        folium.Marker(
            location=(listing.latitude, listing.longitude),
            icon=_pin(),
            popup=folium.Popup(_popup_html(listing), max_width=260),
            tooltip=escape(f"{listing.title}: {format_price(listing.price)}"),
        ).add_to(city_map)
    if listings:
        points = [(listing.latitude, listing.longitude) for listing in listings]
        city_map.fit_bounds(points, padding=(30, 30), max_zoom=14)
    return city_map


def render_map(listings: list[Listing], center: tuple[float, float], zoom: int) -> None:
    # returned_objects=[] stops the page from reloading each time the map is moved.
    st_folium(
        build_map(listings, center, zoom),
        height=600,
        use_container_width=True,
        returned_objects=[],
        key="map",
    )
