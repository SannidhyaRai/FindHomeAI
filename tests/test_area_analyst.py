"""Tests the Area Analyst with a scripted stand-in for the AI, so nothing calls Gemini."""

from pathlib import Path

import pytest
from langchain_core.messages import AIMessage
from langchain_google_genai._function_utils import convert_to_genai_function_declarations
from streamlit.testing.v1 import AppTest

from agents import gemini as gemini_module
from agents.area_analyst import ask_area_analyst
from agents.gemini import AgentError
from agents.tools.area_check import NOT_COVERED, find_area_problems
from agents.tools.areas import (
    AreaBook,
    CompareAreas,
    LookAroundHome,
    NotFound,
    ScoreArea,
    mentioned_areas,
    run_area_tool,
)
from agents.tools.homes import ToolError
from config.settings import MAX_AI_CALLS
from data.listing import Listing
from data.places import CityPlaces, Place, PlaceType, load_city_places
from tests.fakes import FakeModel, call, gemini, homes_heading

APP = str(Path(__file__).resolve().parent.parent / "app.py")
KM = 1 / 111.195


def place(kind: PlaceType, name: str, latitude: float, number: int, **details) -> Place:
    return Place(
        id=f"node/{number}", type=kind, name=name, latitude=latitude, longitude=77.6, **details
    )


def home(title: str, latitude: float, area: str) -> Listing:
    return Listing(
        id=title,
        title=title,
        property_type="apartment",
        city="bangalore",
        locality=area,
        latitude=latitude,
        longitude=77.6,
        source="Test",
        source_date="2026-12-30",
        is_sample=True,
    )


def make_book() -> AreaBook:
    """Hebbal has everything close by. HSR Layout is 11 km south and has very little."""
    north, south = 13.0, 12.9
    places = [
        *[place(PlaceType.SCHOOL, f"Oak School {n}", north + KM, n) for n in range(15)],
        place(PlaceType.SCHOOL, "Lone School", south + KM, 20),
        place(PlaceType.HOSPITAL, "Baptist Hospital", north + 0.5 * KM, 21),
        place(PlaceType.METRO, "Yeshwantpur", north + 0.5 * KM, 22),
        place(PlaceType.MAIN_ROAD, "Bellary Road", north, 23),
        place(PlaceType.BUS_STOP, "Main Stop", north, 24),
        place(PlaceType.SUPERMARKET, "More", north, 25),
        place(PlaceType.MALL, "Esteem Mall", north + KM, 26),
        place(PlaceType.PARK, "Lake Park", north, 27, size_sqm=500_000),
    ]
    return AreaBook(
        CityPlaces(
            source="OpenStreetMap contributors",
            source_url="https://example.com",
            licence="Test",
            source_date="2026-12-30",
            radius_km=3,
            areas={"Hebbal": (north, 77.6), "HSR Layout": (south, 77.6)},
            places=tuple(places),
        ),
        homes=[
            home("Kaveriya Classic", north + 1.2 * KM, "Hebbal"),
            home("Kaveriya Lotus", south, "HSR Layout"),
            home("Rovanta Airport Greens", north, "Hebbal"),
        ],
    )


BOOK = make_book()
HEBBAL = run_area_tool("ScoreArea", {"area": "Hebbal"}, BOOK).facts["Hebbal"]
HSR = run_area_tool("ScoreArea", {"area": "HSR Layout"}, BOOK).facts["HSR Layout"]
CLASSIC = run_area_tool("LookAroundHome", {"name": "Kaveriya Classic"}, BOOK).facts[
    "Kaveriya Classic"
]
GOOD = "Hebbal scores 5.0 for schools, with 15 schools within 2 km."


def ask_app(monkeypatch, question, *replies):
    model = FakeModel(*replies)
    monkeypatch.setattr(gemini_module, "connect", lambda name: model)
    app = AppTest.from_file(APP, default_timeout=60).run()
    app.radio(key="agent").set_value("Area Analyst").run()
    app.chat_input(key="question_area_analyst").set_value(question).run()
    assert not app.exception
    return app


def ask(*replies, question="Is Hebbal good for families?", **kwargs):
    model = FakeModel(*replies)
    return ask_area_analyst(question, BOOK, "Bangalore", gemini=gemini(model), **kwargs), model


# Tools


def test_gemini_accepts_the_tool_descriptions():
    assert len(convert_to_genai_function_declarations([ScoreArea, CompareAreas, LookAroundHome])) == 1


def test_score_area_gives_scores_reasons_and_names():
    assert HEBBAL["categories"]["Schools"] == {
        "score": 5.0,
        "reasons": ("15 schools within 2 km",),
    }
    assert HEBBAL["categories"]["Safety"]["score"] == "Not available"
    assert HEBBAL["nearest_places"]["malls"] == ["Esteem Mall, 1.0 km"]
    assert (HEBBAL["rank"], HEBBAL["areas_ranked"]) == (1, 2)


def test_places_without_a_name_are_still_counted_as_nearest():
    park = Place(id="node/1", type=PlaceType.PARK, latitude=13.0, longitude=77.6, size_sqm=5_000)
    book = AreaBook(BOOK.city.model_copy(update={"places": (park,)}))
    facts = run_area_tool("ScoreArea", {"area": "Hebbal"}, book).facts["Hebbal"]
    assert facts["nearest_places"]["parks"] == ["an unnamed park, less than 0.1 km"]


def test_places_too_far_away_are_not_named():
    assert HSR["nearest_places"]["malls"] == ["None within 3 km"]
    assert HSR["nearest_places"]["open metro stations"][0].startswith("Yeshwantpur, 11.")


def test_compare_ranks_every_area_on_the_chosen_categories():
    facts = run_area_tool("CompareAreas", {"categories": ["Schools", "Healthcare"]}, BOOK).facts
    assert list(facts) == ["Hebbal", "HSR Layout"]
    scores = facts["Hebbal"]["categories"]
    assert set(scores) == {"Schools", "Healthcare"}
    # Both have a weight of 15, so the score is halfway between them.
    halfway = (scores["Schools"] + scores["Healthcare"]) / 2
    assert facts["Hebbal"]["score_for_chosen_categories"] == pytest.approx(halfway, abs=0.05)


@pytest.mark.parametrize(
    ("tool", "args", "message"),
    [
        ("ScoreArea", {"area": "Malleshwaram"}, "no area called Malleshwaram"),
        ("CompareAreas", {"areas": ["Hebbal", "Jigani"]}, "no area called Jigani"),
        ("CompareAreas", {"areas": ["Hebbal"]}, "at least two areas"),
        ("LookAroundHome", {"name": "Palm Villa"}, "no home called Palm Villa"),
        ("DeleteAreas", {}, "no tool called"),
    ],
)
def test_wrong_tool_use_is_explained(tool, args, message):
    with pytest.raises(ToolError, match=message):
        run_area_tool(tool, args, BOOK)


def test_short_and_untidy_area_names_are_recognised():
    assert BOOK.find("hsr  LAYOUT") == "HSR Layout"
    assert mentioned_areas("hsr or hebbal?", BOOK.city.areas) == ["Hebbal", "HSR Layout"]


# Checking answers


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        (GOOD, None),
        ("Hebbal is a mixed bag. It has 15 schools within 2 km and Esteem Mall 1.0 km away.", None),
        ("Hebbal ranks 1 of 2. Safety is not available.", None),
        (NOT_COVERED, None),
        ("Hebbal scores 9.9 for schools.", "9.9 is not a figure"),
        ("Hebbal has 1 school.\nHSR Layout has 15 schools.", "15 is not a figure"),
        ("HSR Layout has 1 school.\nHebbal has more schools (15 vs 1).", None),
        ("Hebbal is near Phoenix Marketcity.", "Phoenix, Marketcity"),
        ("Hebbal is a safe area.", "no data on safety"),
        ("Hebbal is not safe.", "no data on safety"),
        ("Hebbal isn't a good investment.", "no data on safety"),
        ("Hebbal safe nahi hai.", "no data on safety"),
        ("I don't have figures for safety.", None),
        ("There is no information about crime.", None),
        ("Safety ki jaankari uplabdh nahi hai.", None),
        ("Hebbal is a good investment.", "no data on safety"),
    ],
)
def test_answers_are_checked_against_the_scores(answer, problem):
    facts = {"Hebbal": [HEBBAL], "HSR Layout": [HSR]}
    found = find_area_problems(answer, facts, "Is it good?", BOOK.city.areas)
    assert found == [] if problem is None else problem in " ".join(found)


def test_a_mall_named_after_another_area_is_not_that_area():
    hebbal = HEBBAL | {"nearest_places": {"malls": ["Nexus HSR Layout, 2.3 km"]}}
    facts = {"Hebbal": [hebbal], "HSR Layout": [HSR]}
    answer = "Hebbal has 15 schools. Its nearest mall is Nexus HSR Layout, 2.3 km away."
    assert find_area_problems(answer, facts, "Good?", BOOK.city.areas) == []


def test_every_area_in_the_question_must_be_looked_up():
    facts = {"Hebbal": [HEBBAL]}
    found = find_area_problems(GOOD, facts, "hebbal or hsr?", BOOK.city.areas)
    assert "HSR Layout" in found[0]
    found = find_area_problems(f"{GOOD} HSR Layout is worse.", facts, "Good?", BOOK.city.areas)
    assert "never looked up HSR Layout" in found[0]


# The agent


def test_answer_uses_the_tool_and_keeps_the_scores():
    answer, model = ask(call("ScoreArea", area="Hebbal"), AIMessage(GOOD))
    assert (answer.text, answer.ai_calls, answer.tools_used) == (GOOD, 2, ("ScoreArea",))
    assert [score.area for score in answer.scores] == ["Hebbal"]
    assert "Baptist Hospital" in model.seen[1][-1].content


def test_wrong_figure_is_sent_back_to_be_fixed():
    wrong = AIMessage("Hebbal scores 9.9 for schools.")
    answer, model = ask(call("ScoreArea", area="Hebbal"), wrong, AIMessage(GOOD))
    assert "9.9" in model.seen[2][-1].content
    assert answer.text == GOOD and answer.complete


def test_answer_that_stays_wrong_is_replaced_by_the_scores():
    wrong = [AIMessage("Hebbal scores 9.9 for schools.") for _ in range(5)]
    answer, _ = ask(call("ScoreArea", area="Hebbal"), *wrong)
    assert answer.ai_calls == MAX_AI_CALLS and not answer.complete
    assert "9.9" not in answer.text
    assert answer.text.startswith(f"**Hebbal** scores {HEBBAL['overall_score_out_of_10']} out of")


def test_answer_without_looking_anything_up_is_never_shown():
    answer, _ = ask(*[AIMessage("Hebbal is lovely.") for _ in range(5)])
    assert answer.declined and "lovely" not in answer.text


def test_area_without_data_is_declined():
    answer, _ = ask(
        call("ScoreArea", area="Malleshwaram"),
        AIMessage(NOT_COVERED),
        question="How is Malleshwaram?",
    )
    assert answer.declined and answer.complete and answer.scores == ()
    assert answer.text.startswith("I don't know a home or area called Malleshwaram.")
    assert "Hebbal, HSR Layout" in answer.text


def test_other_topics_are_declined_with_directions():
    answer, _ = ask(AIMessage(NOT_COVERED), question="What is stamp duty?")
    assert answer.declined and "ask Scout" in answer.text and "ask Guide" in answer.text


def test_mixed_question_is_not_refused_because_of_its_safety_part():
    reply = "Safety is not available. Hebbal scores 5.0 for schools."
    answer, model = ask(
        AIMessage(NOT_COVERED),
        call("ScoreArea", area="Hebbal"),
        AIMessage(reply),
        question="Is Hebbal safe, and are there schools?",
    )
    assert "Part of that question" in model.seen[1][-1].content
    assert answer.text == reply and not answer.declined


def test_ai_is_only_asked_once_to_reconsider():
    answer, model = ask(
        *[AIMessage(NOT_COVERED) for _ in range(4)], question="Find a flat in Hebbal near the metro"
    )
    assert answer.declined and len(model.seen) == 2


@pytest.mark.parametrize("question", ["Is Hebbal safe?", "Best biryani in Hebbal?"])
def test_refusal_is_accepted_when_nothing_could_be_answered(question):
    answer, model = ask(AIMessage(NOT_COVERED), question=question)
    assert answer.declined and len(model.seen) == 1


def test_unknown_name_is_looked_up_before_giving_up():
    answer, _ = ask(
        AIMessage(NOT_COVERED),
        call("LookAroundHome", name="Malleshwaram"),
        AIMessage(NOT_COVERED),
        question="How is Malleshwaram to live in?",
    )
    assert answer.text.startswith("I don't know a home or area called Malleshwaram.")


# Homes


def test_home_facts_are_measured_from_its_own_pin():
    nearest = CLASSIC["nearest_places"]
    assert nearest["schools"][0].endswith(", 0.2 km")  # 1.0 km from the middle of Hebbal
    assert nearest["hospitals"] == ["Baptist Hospital, 0.7 km"]
    assert (CLASSIC["area"], "score" in CLASSIC) == ("Hebbal", False)


@pytest.mark.parametrize("name", ["kaveriya classic", "Kaveria Clasic", "classic kaveriya"])
def test_home_names_can_be_a_little_wrong(name):
    assert BOOK.find_home(name).title == "Kaveriya Classic"


@pytest.mark.parametrize(
    ("name", "options"),
    [("Kaveriya", ("Kaveriya Classic", "Kaveriya Lotus")), ("Airport", ()), ("Malleshwaram", ())],
)
def test_unclear_home_names_are_never_guessed(name, options):
    with pytest.raises(NotFound) as error:
        BOOK.find_home(name)
    assert error.value.options == options


def test_home_question_is_answered_from_its_pin():
    text = (
        "Kaveriya Classic is in Hebbal. The nearest hospital is Baptist Hospital, 0.7 km away, "
        "and the nearest school is 0.2 km away."
    )
    answer, _ = ask(
        call("LookAroundHome", name="Kaveriya Classic"),
        AIMessage(text),
        question="How is Kaveriya Classic for living?",
    )
    assert (answer.text, answer.complete, answer.ai_calls) == (text, True, 2)
    assert answer.homes == ("Kaveriya Classic",)
    assert [score.area for score in answer.scores] == ["Hebbal"]


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ("Kaveriya Classic has a school 0.2 km away.", None),
        ("Kaveriya Classic is in Hebbal. The nearest school is 0.2 km away.", None),
        ("Kaveriya Classic is in Hebbal. The nearest school is 0.3 km away.", "0.3 is not"),
        ("Kaveriya Classic is near Phoenix Marketcity.", "Phoenix, Marketcity"),
        # 0.2 km is a real distance here, but it belongs to the school.
        ("Kaveriya Classic is near Baptist Hospital at a distance of 0.2 km.", "is 0.7 km away"),
        ("Kaveriya Classic has Baptist Hospital (0.2 km).", "not 0.2 km"),
        ("Kaveriya Classic has Baptist Hospital, 0.7 km away, and a school 0.2 km away.", None),
        ("Near Kaveriya Classic is Baptist Hospital, and the nearest school is 0.2 km away.", None),
        ("Kaveriya Lotus has a hospital 0.7 km away.", "0.7 is not"),
        ("Kaveriya Classic is a safe home.", "no data on safety"),
    ],
)
def test_answers_about_homes_are_checked(answer, problem):
    lotus = run_area_tool("LookAroundHome", {"name": "Kaveriya Lotus"}, BOOK).facts
    facts = {"Kaveriya Classic": [CLASSIC], "Kaveriya Lotus": [lotus["Kaveriya Lotus"]]}
    found = find_area_problems(answer, facts, "Good?", BOOK.city.areas, BOOK.homes)
    assert found == [] if problem is None else problem in " ".join(found)


def test_every_home_in_the_question_must_be_looked_up():
    facts = {"Kaveriya Classic": [CLASSIC]}
    question = "kaveriya classic in hebbal, or Kaveriya Lotus?"
    [problem] = find_area_problems("Fine.", facts, question, BOOK.city.areas, BOOK.homes)
    assert "Kaveriya Lotus" in problem and "Hebbal" not in problem


def test_unclear_name_asks_which_home_even_if_the_ai_picks_one():
    answer, model = ask(
        call("LookAroundHome", name="Kaveriya"),
        call("LookAroundHome", name="Kaveriya Lotus"),
        AIMessage("Kaveriya Lotus is nice."),
        question="How is Kaveriya?",
    )
    assert "Don't choose a home" in model.seen[2][-1].content
    assert answer.declined and answer.complete
    assert "- Kaveriya Classic (Hebbal)\n- Kaveriya Lotus (HSR Layout)" in answer.text


def test_unknown_name_is_mentioned_beside_a_good_answer():
    lookups = [call("ScoreArea", area="Hebbal"), call("ScoreArea", area="Jigani")]
    replies = [*lookups, AIMessage(GOOD)]
    answer, _ = ask(*replies, question="Hebbal or Jigani?")
    assert answer.text.startswith(GOOD) and "called Jigani" in answer.text


def test_outage_after_finding_a_home_still_shows_its_distances():
    answer, _ = ask(
        call("LookAroundHome", name="Kaveriya Classic"),
        RuntimeError("503 UNAVAILABLE"),
        question="How is Kaveriya Classic?",
    )
    assert "- Hospital: Baptist Hospital, 0.7 km" in answer.text


def test_outage_after_the_lookup_still_shows_the_scores():
    answer, _ = ask(call("CompareAreas"), RuntimeError("503 UNAVAILABLE"))
    assert not answer.complete
    assert answer.text.startswith("The highest scores out of 10:\n\n1. Hebbal: ")


def test_summary_still_says_when_safety_was_asked_about():
    failure = RuntimeError("503 UNAVAILABLE")
    answer, _ = ask(call("ScoreArea", area="Hebbal"), failure, question="Is Hebbal safe?")
    assert "safety and price growth are not available" in answer.text


def test_outage_before_the_lookup_raises_an_error():
    with pytest.raises(AgentError):
        ask(RuntimeError("503 UNAVAILABLE"))


def test_call_cap_stops_endless_lookups():
    answer, model = ask(*[call("ScoreArea", area="Hebbal") for _ in range(10)])
    assert len(model.seen) == MAX_AI_CALLS and model.choices[-1] == "none"
    assert answer.text.startswith("**Hebbal** scores")


# The app


def test_area_chat_credits_openstreetmap_and_leaves_the_homes_alone(monkeypatch):
    text = "Hebbal is well placed for healthcare."
    model = FakeModel(call("ScoreArea", area="Hebbal"), AIMessage(text))
    monkeypatch.setattr(gemini_module, "connect", lambda name: model)
    app = AppTest.from_file(APP, default_timeout=60).run()
    app.radio(key="agent").set_value("Area Analyst").run()
    app.chat_input(key="question_area_analyst").set_value("Is Hebbal good?").run()
    assert not app.exception
    assert any(item.value == text for item in app.markdown)
    sources = next(item.value for item in app.caption if "**Sources**" in item.value)
    assert "OpenStreetMap contributors" in sources and "2026" in sources
    assert any(item.value == homes_heading() for item in app.subheader)


def test_home_answers_say_that_the_home_is_a_sample(monkeypatch):
    text = "Kaveriya Classic is in Jayanagar."
    model = FakeModel(call("LookAroundHome", name="Kaveriya Classic"), AIMessage(text))
    monkeypatch.setattr(gemini_module, "connect", lambda name: model)
    app = AppTest.from_file(APP, default_timeout=60).run()
    app.radio(key="agent").set_value("Area Analyst").run()
    app.chat_input(key="question_area_analyst").set_value("How is Kaveriya Classic?").run()
    assert not app.exception
    assert any(item.value == text for item in app.markdown)
    assert any(item.value.startswith("Kaveriya Classic is a sample home.") for item in app.info)


def test_breakdown_shows_each_score_with_its_reasons(monkeypatch):
    lookup = call("ScoreArea", area="Hebbal")
    app = ask_app(monkeypatch, "Is Hebbal good?", lookup, AIMessage("It is mixed."))
    score = AreaBook(load_city_places("bangalore")).scores["Hebbal"]
    [breakdown] = app.expander
    assert breakdown.label == f"Hebbal: {score.overall:.1f} out of 10"
    captions = [item.value for item in breakdown.caption]
    for category in score.categories:
        assert " · ".join(category.reasons) in captions
    shown = [item.value for item in breakdown.markdown]
    assert ":small[**Safety and Growth:** Not available]" in shown


def test_breakdown_for_a_home_is_its_areas_score(monkeypatch):
    lookup = call("LookAroundHome", name="Kaveriya Classic")
    answer = AIMessage("Kaveriya Classic is in Jayanagar.")
    app = ask_app(monkeypatch, "How is Kaveriya Classic?", lookup, answer)
    assert app.expander[0].label.startswith("Jayanagar (around Kaveriya Classic): ")


def test_comparison_is_shown_as_a_table_with_the_best_first(monkeypatch):
    lookup = call("CompareAreas", categories=["Schools"])
    app = ask_app(monkeypatch, "Best for schools?", lookup, AIMessage("Koramangala is best."))
    table = app.dataframe[0].value
    assert list(table["Schools"]) == sorted(table["Schools"], reverse=True)
    assert len(table) == 12 and "Safety" not in table
    assert any("Safety and Growth: Not available" in item.value for item in app.caption)


def test_declined_answer_shows_no_scores(monkeypatch):
    app = ask_app(monkeypatch, "Best biryani?", AIMessage(NOT_COVERED))
    assert not app.expander and not app.dataframe


def test_app_survives_when_the_places_cannot_be_read(monkeypatch):
    def broken(city):
        raise ValueError("bad file")

    monkeypatch.setattr("data.places.load_city_places", broken)
    monkeypatch.setattr(gemini_module, "connect", lambda name: FakeModel())
    app = AppTest.from_file(APP, default_timeout=60).run()
    app.radio(key="agent").set_value("Area Analyst").run()
    app.chat_input(key="question_area_analyst").set_value("Is Hebbal good?").run()
    assert not app.exception
    assert "scores are not available right now" in app.chat_message[-1].markdown[0].value
    assert any(item.value == homes_heading() for item in app.subheader)
