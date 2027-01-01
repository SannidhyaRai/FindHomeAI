"""Known prices in, expected verdicts and suggestions out."""

import pytest

from config.settings import LAKH
from data.listing import PropertyType
from data.loader import load_sample_listings
from utils.price_check import SuggestionKind, Verdict, check_price, find_similar


@pytest.fixture
def flat(make_listing):
    """A flat of 1,000 sq ft, so ₹1 lakh is ₹100 per sq ft."""

    def make(name, lakh=100, **changes):
        price = None if lakh is None else round(lakh * LAKH)
        return make_listing(**({"id": name, "title": name, "price": price} | changes))

    return make


@pytest.fixture
def others(flat):
    """Three similar flats. The middle price is ₹10,000 per sq ft."""
    return [flat("cheap", 90), flat("middle", 100), flat("dear", 140)]


def names(check):
    return [item.home.title for item in check.suggestions]


@pytest.mark.parametrize(
    ("lakh", "gap", "verdict"),
    [
        (80, -20, Verdict.BUY),
        (100, 0, Verdict.BUY),
        (105, 5, Verdict.BUY),
        (105.4, 5, Verdict.BUY),  # Shown as 5%, so it is judged as 5%
        (106, 6, Verdict.WAIT),
        (115, 15, Verdict.WAIT),
        (116, 16, Verdict.AVOID),
        (200, 100, Verdict.AVOID),
    ],
)
def test_verdict_follows_the_gap(flat, others, lakh, gap, verdict):
    check = check_price(flat("home", lakh), others)
    assert (check.gap, check.verdict, check.middle_rate) == (gap, verdict, 10_000)


def test_reason_says_what_was_compared(flat, others):
    reason = check_price(flat("home", 120), others).reason
    assert reason == "Priced 20% above 3 similar homes in Whitefield"
    assert "20% below" in check_price(flat("home", 80), others).reason
    assert "about the same as 3" in check_price(flat("home", 100), others).reason


def test_price_per_sqft_is_compared_and_not_the_price(flat, others):
    bigger = flat("home", 130, area_sqft=1300)
    assert check_price(bigger, others).gap == 0


def test_similar_homes_share_the_area_type_and_size(flat):
    home = flat("home")
    wrong = [
        flat("elsewhere", locality="Hebbal"),
        flat("other city", city="noida"),
        flat("villa", property_type="villa"),
        flat("too small", area_sqft=599),
        flat("too big", area_sqft=1401),
        flat("no price", None),
        flat("no size", area_sqft=None),
    ]
    right = [flat("small", area_sqft=600), flat("big", area_sqft=1400), flat("same")]
    assert [item.title for item in find_similar(home, [home, *wrong, *right])] == [
        "same",
        "small",
        "big",
    ]


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"lakh": None}, "price is not available"),
        ({"area_sqft": None}, "size is not available"),
        ({"property_type": "villa"}, "too few villas"),
        ({"locality": "Hebbal"}, "No similar homes were found in Hebbal"),
    ],
)
def test_no_verdict_without_enough_to_compare(flat, others, changes, reason):
    check = check_price(flat("home", **changes), others)
    assert check.verdict is None and check.gap is None and check.middle_rate is None
    assert reason in check.reason


def test_two_similar_homes_are_not_enough(flat, others):
    assert "Only 2 similar homes were found" in check_price(flat("home"), others[:2]).reason
    assert "Only 1 similar home was found" in check_price(flat("home"), others[:1]).reason


def test_suggestions_are_fairly_priced_and_cost_less(flat, others):
    check = check_price(flat("home", 130), others)
    assert check.kind is SuggestionKind.FAIR
    assert names(check) == ["cheap", "middle"]  # And not "dear"
    assert [item.gap for item in check.suggestions] == [-10, 0]


def test_suggestions_with_the_same_bhk_come_first(flat):
    homes = [flat("two", 90, bhk=2), flat("three", 100, area_sqft=1100), flat("dear", 140)]
    check = check_price(flat("home", 130), homes)
    assert names(check) == ["three", "two"]
    assert [item.bhk_change for item in check.suggestions] == [0, -1]


def test_at_most_three_suggestions(flat):
    homes = [flat(f"flat {number}", 90) for number in range(6)]
    assert len(check_price(flat("home", 130), homes).suggestions) == 3


def test_smallest_gap_is_shown_when_no_cheaper_home_is_fair(flat):
    # Each fairly priced flat is larger, so it costs more in total than the home asked about.
    homes = [
        flat("fair", 130, area_sqft=1300),
        flat("lowest", 124, area_sqft=1300),
        flat("dear", 140),
    ]
    check = check_price(flat("home", 120), homes)
    assert check.verdict is Verdict.AVOID and check.kind is SuggestionKind.SMALLEST_GAP
    assert names(check) == ["lowest"] and check.suggestions[0].gap == -5


def test_a_fair_price_needs_no_other_homes(flat, others):
    check = check_price(flat("home", 100), others)
    assert check.suggestions == () and check.kind is None


def test_without_a_verdict_the_closest_homes_are_shown_without_a_gap(flat):
    home = flat("home", property_type="villa")
    homes = [
        flat("far", property_type="villa", locality="Hebbal", latitude=13.04),
        flat("near", property_type="villa", locality="Marathahalli", latitude=12.98),
        flat("same area", property_type="villa"),
        flat("no price", None, property_type="villa"),
        flat("flat"),
    ]
    check = check_price(home, [home, *homes])
    assert check.kind is SuggestionKind.CLOSEST
    assert names(check) == ["same area", "near", "far"]
    assert all(item.gap is None for item in check.suggestions)


def test_nothing_to_suggest_when_there_are_no_other_homes(flat):
    home = flat("home")
    check = check_price(home, [home])
    assert check.verdict is None and check.suggestions == () and check.kind is None


def test_every_sample_home_gets_a_verdict_or_a_reason_and_somewhere_to_go_next():
    listings = load_sample_listings("bangalore")
    for home in listings:
        check = check_price(home, listings)
        assert check.reason
        assert home not in [item.home for item in check.suggestions]
        if check.verdict is not Verdict.BUY:
            assert check.suggestions, home.title
        if check.verdict in (Verdict.WAIT, Verdict.AVOID):
            assert check.kind is SuggestionKind.FAIR, home.title
        if home.property_type is not PropertyType.APARTMENT:
            assert check.verdict is None
