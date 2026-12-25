"""Tests Guide with a scripted stand-in for the AI, so nothing calls Gemini."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage
from langchain_google_genai._function_utils import convert_to_genai_function_declarations
from streamlit.testing.v1 import AppTest

from agents import guide
from agents.common import AgentError, ChatTurn
from agents.guide import DECLINED, SearchGuides, ask_guide
from agents.tools.citations import NOT_COVERED, find_problems, renumber
from config.settings import MAX_AI_CALLS
from rag.embeddings import EmbeddingError
from rag.guides import load_guides
from tests.fakes import FakeModel, call

APP = str(Path(__file__).resolve().parent.parent / "app.py")
SECTIONS = {section.id: section for section in load_guides()}
FEE = SECTIONS["karnataka-registration/registration-fee"]
DUTY = SECTIONS["karnataka-registration/stamp-duty"]
BOOKING = SECTIONS["rera-rights/booking-amount-limit"]


class FakeIndex:
    """Returns the given sections for every search."""

    def __init__(self, *sections):
        self.sections = sections

    def search_guides(self, text, limit):
        return [SimpleNamespace(section=section) for section in self.sections[:limit]]


class BrokenIndex:
    def search_guides(self, text, limit):
        raise EmbeddingError("busy")


SEARCH = {"query": "registration fee"}


def ask(*replies, question="What is the registration fee?", index=None, **kwargs):
    model = FakeModel(call("SearchGuides", **SEARCH), *replies)
    answer = ask_guide(question, index or FakeIndex(FEE, DUTY, BOOKING), model=model, **kwargs)
    return answer, model


# Checking answers


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ("The fee is 2% [1].", None),
        ("It is 2%, or ₹2 lakh on a ₹1 crore home [1]. Stamp duty is separate [2].", None),
        ("1. The fee is 2% [1].\n2. A builder can take 10% [3].", None),
        ("The fee is 2%.", "cites no section"),
        ("The fee is 2% [7].", "no section 7"),
        ("The fee is 2% [1] and stamp duty is 5% [2].", "not in the cited sections: 5"),
        ("A builder can take 10% [1].", "not in the cited sections: 10"),
        ("On ₹80 lakh you pay ₹1.6 lakh, or 2% [1].", "not in the cited sections: 1.6"),
        (NOT_COVERED, None),
    ],
)
def test_answers_are_checked_against_their_sources(answer, problem):
    found = find_problems(answer, [FEE, DUTY, BOOKING], "What do I pay on 80 lakh?")
    assert found == [] if problem is None else problem in found[0]


def test_citations_are_numbered_in_reading_order():
    text, sources = renumber("Up to 10% [3]. The fee is 2% [1, 3].", [FEE, DUTY, BOOKING])
    assert text == "Up to 10% [1]. The fee is 2% [1][2]."
    assert sources == (BOOKING, FEE)


# The agent


def test_gemini_accepts_the_tool_description():
    assert convert_to_genai_function_declarations([SearchGuides])


def test_answer_comes_with_its_sources():
    answer, model = ask(AIMessage("The fee is 2% [1]."))
    assert (answer.text, answer.sources, answer.ai_calls) == ("The fee is 2% [1].", (FEE,), 2)
    assert model.choices[0] == "any"  # It must search before answering
    assert '"applies_to": "Karnataka"' in model.seen[1][-1].content


def test_guide_says_when_it_does_not_know():
    answer, _ = ask(AIMessage(NOT_COVERED), question="Best biryani?")
    assert answer.declined and answer.text == DECLINED and answer.sources == ()


def test_unsupported_answer_is_sent_back_to_be_fixed():
    answer, model = ask(AIMessage("Stamp duty is 5% [2]."), AIMessage("The rate isn't confirmed [2]."))
    assert "not in the cited sections: 5" in model.seen[2][-1].content
    assert answer.text == "The rate isn't confirmed [1]."
    assert answer.sources == (DUTY,)


def test_answer_that_stays_unsupported_is_replaced_by_the_guides_own_words():
    wrong = [AIMessage("Stamp duty is 5% [2].") for _ in range(5)]
    answer, _ = ask(*wrong)
    assert answer.ai_calls == MAX_AI_CALLS
    assert "5%" not in answer.text and DUTY.text in answer.text


def test_answer_without_any_source_is_never_shown():
    answer, _ = ask(*[AIMessage("Trust me, it's 2%.") for _ in range(5)])
    assert answer.declined and answer.text == DECLINED


def test_call_cap_stops_endless_searching():
    model = FakeModel(*[call("SearchGuides", **SEARCH) for _ in range(10)])
    answer = ask_guide("Fee?", FakeIndex(FEE), model=model)
    assert answer.declined and len(model.seen) == MAX_AI_CALLS
    assert model.choices[-1] == "none"


def test_sections_keep_their_number_across_searches():
    answer, model = ask(call("SearchGuides", query="again"), AIMessage("It is 2% [1]."))
    assert answer.sources == (FEE,)
    assert model.seen[2][-1].content == model.seen[1][-1].content


def test_failures_raise_an_error():
    with pytest.raises(AgentError):
        ask(RuntimeError("quota"))
    with pytest.raises(AgentError):
        ask(index=BrokenIndex())


def test_old_citation_numbers_are_removed_from_history():
    history = [ChatTurn("user", "Fee?"), ChatTurn("assistant", "It is 2% [1].")]
    _, model = ask(AIMessage("Yes, 2% [1]."), history=history)
    assert model.seen[0][2].content == "It is 2%."


# The app


def test_guide_chat_shows_sources_and_leaves_the_homes_alone(monkeypatch):
    script = call("SearchGuides", **SEARCH), AIMessage("The fee is 2% [1].")
    monkeypatch.setattr(guide, "make_model", lambda: FakeModel(*script))
    monkeypatch.setattr("rag.search.SearchIndex.search_guides", FakeIndex(FEE).search_guides)
    app = AppTest.from_file(APP, default_timeout=60).run()
    app.radio(key="agent").set_value("Guide").run()
    app.chat_input(key="question_guide").set_value("Registration fee?").run()
    assert not app.exception
    assert any(item.value == "The fee is 2% [1]." for item in app.markdown)
    sources = next(item.value for item in app.caption if "**Sources**" in item.value)
    assert "Karnataka, checked 25 Dec 2026" in sources and FEE.sources[0].url in sources
    assert any(item.value == "32 of 32 homes" for item in app.subheader)

    app.radio(key="agent").set_value("Scout").run()
    assert not any("The fee is 2%" in item.value for item in app.markdown)


def test_guide_says_when_gemini_is_down(monkeypatch):
    monkeypatch.setattr(guide, "make_model", lambda: FakeModel(RuntimeError("503")))
    app = AppTest.from_file(APP, default_timeout=60).run()
    app.radio(key="agent").set_value("Guide").run()
    app.chat_input(key="question_guide").set_value("Registration fee?").run()
    assert not app.exception
    assert any("Guide isn't available" in item.value for item in app.markdown)
