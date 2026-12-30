"""Runs the real app without a browser."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from config.settings import CRORE, DEFAULT_CITY, LAKH
from data.listing import PropertyType
from data.loader import load_sample_listings
from tests import fakes
from ui.components.map_view import build_map

APP = str(Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture
def app():
    result = AppTest.from_file(APP, default_timeout=30).run()
    assert not result.exception
    return result


def homes_heading(app) -> str:
    return next(item.value for item in app.subheader if item.value.endswith("homes"))


def test_app_starts_with_every_home_and_a_sample_label(app):
    assert homes_heading(app) == fakes.homes_heading()
    assert "Sample data" in app.warning[0].value


def test_price_range_uses_both_limits(app):
    app.select_slider(key="price").set_value((75 * LAKH, 1 * CRORE)).run()
    assert not app.exception
    shown = int(homes_heading(app).split()[0])
    prices = [text.value for text in app.markdown if text.value.startswith("**₹")]
    assert shown == len(prices) > 0
    assert all(75 <= float(p.strip("*₹").split()[0]) < 100 or p == "**₹1.00 Crore**" for p in prices)


def test_cards_show_the_description_and_floor_only_where_it_applies(app):
    flat = load_sample_listings(DEFAULT_CITY)[0]
    text = [item.value for item in app.markdown]
    assert flat.description in text
    assert any("**Floor:** 9th" in value and "**Facing:** East" in value for value in text)
    app.multiselect(key="property_types").select("Plot").run()
    assert any("**Area:**" in item.value for item in app.markdown)
    assert not any("**Floor:**" in item.value for item in app.markdown)


def test_message_when_nothing_matches(app):
    app.multiselect(key="property_types").select("Plot").run()
    assert homes_heading(app) == fakes.homes_heading(property_types={PropertyType.PLOT})
    app.multiselect(key="bhk").select(3).run()
    assert not app.exception
    assert homes_heading(app).startswith("0 of ")
    assert "No homes match" in app.info[0].value


def test_map_has_a_pin_per_home_and_escapes_text(make_listing):
    homes = [make_listing(id="a", title="<script>bad()</script>"), make_listing(id="b")]
    html = build_map(homes, (12.97, 77.59), 11).get_root().render()
    assert html.count("L.marker(") == 2
    assert html.count("L.divIcon(") == 2  # Not the default image, which can fail to load
    assert "<script>bad()" not in html
