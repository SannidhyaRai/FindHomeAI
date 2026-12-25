"""Tests Scout with a scripted stand-in for the AI, so nothing calls Gemini."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage
from langchain_google_genai._function_utils import convert_to_genai_function_declarations
from streamlit.testing.v1 import AppTest

from agents import scout
from agents.scout import ScoutError, ask_scout
from agents.tools.homes import (
    SearchHomes,
    ToolError,
    WidenSearch,
    describe,
    format_filters,
    nearby_localities,
    outside_request,
    search_homes,
    widen_search,
)
from agents.tools.request_check import find_mismatches
from config.settings import LAKH, MAX_AI_CALLS
from data.loader import load_sample_listings
from rag.embeddings import EmbeddingError
from utils.filters import ListingFilters, SortBy, filter_listings
from utils.geo import distance_km

APP = str(Path(__file__).resolve().parent.parent / "app.py")
HOMES = load_sample_listings("bangalore")


class FakeIndex:
    """Returns the dearest home first, so its order differs from the default."""

    def search_homes(self, text, filters, limit):
        found = sorted(filter_listings(HOMES, filters), key=lambda home: -(home.price or 0))
        return [SimpleNamespace(listing=home) for home in found[:limit]]


class BrokenIndex:
    def search_homes(self, text, filters, limit):
        raise EmbeddingError("busy")


class FakeModel:
    """Replays a script. Each entry is a reply, or an error to raise."""

    def __init__(self, *script):
        self.script = list(script)
        self.seen = []
        self.choices = []

    def bind_tools(self, tools, tool_choice=None):
        def invoke(messages):
            self.seen.append(messages)
            self.choices.append(tool_choice)
            step = self.script.pop(0)
            if isinstance(step, Exception):
                raise step
            return step

        return SimpleNamespace(invoke=invoke)


def call(tool, **args):
    return AIMessage("", tool_calls=[{"name": tool, "args": args, "id": f"{tool}-{len(args)}"}])


def ask(model, question="2 BHK please", **kwargs):
    return ask_scout(question, HOMES, FakeIndex(), "Bangalore", model=model, **kwargs)


def search(index=None, **args):
    return search_homes(SearchHomes(**args), HOMES, index or FakeIndex())


def widen(previous, **args):
    return widen_search(WidenSearch(**args), previous, HOMES, FakeIndex())


# Tools


def test_search_turns_words_into_filters():
    found = search(bhk=[2], max_price_lakh=130, localities=["whitefield"])
    assert found.request == ListingFilters(
        bhk=frozenset({2}), max_price=130 * LAKH, localities=frozenset({"Whitefield"})
    )
    assert [home.title for home in found.listings] == ["Ashvanta Palmrise"]
    assert format_filters(found.request) == "2 BHK · up to ₹1.30 Crore · Whitefield"


def test_search_rejects_unknown_localities_and_swapped_prices():
    with pytest.raises(ToolError, match="Jayanagar"):
        search(localities=["Jayanagar"])
    with pytest.raises(ToolError, match="higher"):
        search(min_price_lakh=90, max_price_lakh=80)


def test_order_uses_wishes_unless_the_user_asked_for_a_sort():
    prices = [home.price for home in search(bhk=[2], preferences="quiet").listings]
    assert prices == sorted(prices, reverse=True)  # The fake index's order
    prices = [h.price for h in search(bhk=[2], preferences="quiet", sort_by=SortBy.PRICE_LOW).listings]
    assert prices == sorted(prices)


def test_search_still_works_when_embeddings_fail():
    found = search(BrokenIndex(), bhk=[2], preferences="quiet")
    assert len(found.listings) == 9
    assert not found.preferences_used


def test_widening_records_every_change_and_puts_exact_matches_first():
    first = search(bhk=[2], max_price_lakh=130, localities=["Whitefield"])
    wider = widen(first, max_price_lakh=140, add_localities=["Marathahalli"], add_bhk=[1])
    assert wider.request == first.request
    assert wider.changes == (
        "Raised the maximum price from ₹1.30 Crore to ₹1.40 Crore",
        "Added nearby Marathahalli",
        "Included 1 BHK homes",
    )
    differences = [outside_request(home, wider.request) for home in wider.listings]
    assert differences[0] == []
    assert all(differences[1:]) and len(differences) > 1


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"max_price_lakh": 200}, "at most 156"),
        ({"max_price_lakh": 120}, "above 130"),
        ({"add_localities": ["Yelahanka"]}, "Not close enough"),
        ({"any_possession": True}, "nothing to widen"),
        ({"add_bhk": [3]}, "must not change"),
        ({}, "Nothing was widened"),
    ],
)
def test_widening_refuses_changes_that_go_too_far(change, message):
    first = search(bhk=[2], max_price_lakh=130, localities=["Whitefield"], firm_limits=["bhk"])
    with pytest.raises(ToolError, match=message):
        widen(first, **change)


def test_widening_is_refused_when_enough_homes_fit():
    with pytest.raises(ToolError, match="already fit"):
        widen(search(bhk=[2], max_price_lakh=200), max_price_lakh=210)


def test_ai_sees_ways_to_widen_but_not_firm_ones():
    options = describe(search(bhk=[2], max_price_lakh=75), HOMES)["ways_to_widen"]
    assert "max_price_lakh=82.5 adds 1" in options
    firm = search(bhk=[2], max_price_lakh=75, firm_limits=["max_price"])
    assert not any("max_price" in option for option in describe(firm, HOMES)["ways_to_widen"])


def test_ai_is_told_about_homes_without_a_price():
    found = search(bhk=[4], localities=["Koramangala"], max_price_lakh=600)
    assert describe(found, HOMES)["fits_but_price_not_listed"] == 1


def test_distances():
    assert distance_km((12.9716, 77.5946), (12.9716, 77.5946)) == 0
    assert distance_km((12.9716, 77.5946), (13.0827, 80.2707)) == pytest.approx(290, abs=3)
    near = nearby_localities(frozenset({"Koramangala"}), HOMES)
    assert next(iter(near)) == "HSR Layout"
    assert "Yelahanka" not in near


@pytest.mark.parametrize(
    ("question", "args", "problem"),
    [
        ("ready 2bhk in hsr", {}, "mentioned 2 BHK"),
        ("3 BHK in Hebbal", {"bhk": [3, 4]}, "3 BHK only"),
        ("budget is 80L", {"max_price_lakh": 85}, "never mentioned 85"),
        ("under 1.3 crore", {}, "no price limit"),
        ("at least 3 bedrooms", {"bhk": [3, 4]}, None),
        ("5 bhk", {"bhk": [4]}, None),
        ("between 1 and 2 crore", {"min_price_lakh": 100, "max_price_lakh": 200}, None),
        ("under 80,00,000 or 80 lakh", {"max_price_lakh": 80}, None),
        ("not 2 BHK, make it 3 BHK", {"bhk": [3]}, None),
        ("a quiet home", {}, None),
        ("ghar Electronic City mein", {}, "mentioned Electronic City"),
        ("2bhk in hsr", {"bhk": [2]}, "mentioned HSR Layout"),
        ("home in hsr", {"localities": ["hsr layout"]}, None),
    ],
)
def test_search_is_compared_with_what_the_user_typed(question, args, problem):
    found = find_mismatches(question, SearchHomes(**args), {"Electronic City", "HSR Layout"})
    assert found == [] if problem is None else problem in found[0]


# The agent


def test_gemini_accepts_the_tool_descriptions():
    """The library checks these just before a call, which the scripted model never reaches."""
    assert convert_to_genai_function_declarations([SearchHomes, WidenSearch])


def test_simple_question_takes_two_calls():
    model = FakeModel(call("SearchHomes", bhk=[2]), AIMessage("Nine homes fit."))
    answer = ask(model)
    assert (answer.text, answer.ai_calls, answer.tools_used) == ("Nine homes fit.", 2, ("SearchHomes",))
    assert len(answer.results.listings) == 9


def test_agent_can_widen_then_answer():
    model = FakeModel(
        call("SearchHomes", bhk=[2], max_price_lakh=75),
        call("WidenSearch", max_price_lakh=82.5),
        AIMessage("Nothing under budget, but one is close."),
    )
    answer = ask(model)
    assert answer.ai_calls == 3
    assert [home.title for home in answer.results.listings] == ["Suryamitra Techvista"]
    assert answer.results.changes


def test_agent_cannot_loosen_a_request_by_searching_again():
    model = FakeModel(
        call("SearchHomes", bhk=[2], max_price_lakh=75),
        call("SearchHomes", bhk=[2], max_price_lakh=200),
        AIMessage("Nothing fits."),
    )
    answer = ask(model)
    assert answer.results.request.max_price == 75 * LAKH
    assert "already searched" in model.seen[-1][-1].content


def test_call_cap_stops_an_agent_that_never_answers():
    model = FakeModel(*[call("SearchHomes", bhk=[2]) for _ in range(10)])
    answer = ask(model)
    assert answer.ai_calls == MAX_AI_CALLS == len(model.seen)
    assert model.choices[-1] == "none"
    assert answer.text.startswith("I found 9 homes")


def test_agent_must_fix_a_changed_number_before_homes_are_shown():
    model = FakeModel(
        call("SearchHomes", bhk=[1], max_price_lakh=85),
        call("SearchHomes", bhk=[1], max_price_lakh=80),
        AIMessage("Done."),
    )
    answer = ask(model, "1 BHK, budget 80L")
    assert "never mentioned 85 lakh" in model.seen[1][-1].content
    assert answer.results.request.max_price == 80 * LAKH


def test_a_wrong_check_cannot_block_the_agent():
    """'Not Hebbal' looks like a missing locality, so the AI may insist."""
    searches = [call("SearchHomes", bhk=[2]) for _ in range(3)]
    answer = ask(FakeModel(*searches, AIMessage("Done.")), "2 BHK, but not Hebbal")
    assert answer.results is not None
    assert answer.ai_calls == MAX_AI_CALLS


def test_bad_tool_arguments_are_sent_back_to_the_ai():
    model = FakeModel(call("SearchHomes", bhk=[9]), call("SearchHomes", bhk=[4]), AIMessage("Done."))
    answer = ask(model, "a home with 9 BHK")
    assert model.seen[1][-1].content.startswith("Error:")
    assert answer.results.request.bhk == {4}


def test_failure_before_searching_raises_but_after_searching_keeps_the_homes():
    with pytest.raises(ScoutError):
        ask(FakeModel(RuntimeError("quota")))
    answer = ask(FakeModel(call("SearchHomes", bhk=[2]), RuntimeError("quota")))
    assert len(answer.results.listings) == 9
    assert answer.text.startswith("I found 9 homes")


def test_follow_up_message_includes_the_last_search():
    model = FakeModel(AIMessage("Sure."))
    ask(model, "make it 3 BHK", previous=search(bhk=[2], max_price_lakh=130))
    assert "2 BHK · up to ₹1.30 Crore" in model.seen[0][0].content


# The app


def run_app(monkeypatch, *script, question="2 BHK under 75 lakh"):
    model = FakeModel(*script)
    monkeypatch.setattr(scout, "make_model", lambda: model)
    app = AppTest.from_file(APP, default_timeout=60).run()
    return app.chat_input(key="scout_question").set_value(question).run()


def titles(app):
    return [item.value for item in app.subheader]


def test_chat_updates_the_homes_and_says_what_changed(monkeypatch):
    app = run_app(
        monkeypatch,
        call("SearchHomes", bhk=[2], max_price_lakh=75),
        call("WidenSearch", max_price_lakh=82.5),
        AIMessage("One home is just over budget."),
    )
    assert not app.exception
    assert "1 of 32 homes" in titles(app)
    assert any("Raised the maximum price from ₹75.00 Lakh" in item.value for item in app.info)
    assert any("₹5.00 Lakh over your budget" in item.value for item in app.markdown)

    app.button(key="clear_scout").click().run()
    assert "32 of 32 homes" in titles(app)


def test_using_a_filter_replaces_scouts_homes(monkeypatch):
    script = call("SearchHomes", bhk=[2]), AIMessage("Nine homes.")
    app = run_app(monkeypatch, *script, question="2 BHK homes")
    assert "9 of 32 homes" in titles(app)
    app.multiselect(key="property_types").select("Plot").run()
    assert "2 of 32 homes" in titles(app)


def test_filters_keep_working_when_gemini_is_down(monkeypatch):
    app = run_app(monkeypatch, RuntimeError("503"))
    assert not app.exception
    assert any("Scout isn't available" in item.value for item in app.markdown)
    app.multiselect(key="property_types").select("Plot").run()
    assert "2 of 32 homes" in titles(app)
