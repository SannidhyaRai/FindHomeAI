"""The chat box, where visitors choose which agent to ask."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

import streamlit as st

from agents.tools.homes import HomeResults, format_filters
from config.settings import (
    ANSWER_CACHE_SECONDS,
    ANSWER_CACHE_SIZE,
    MAX_QUESTION_LENGTH,
    MAX_QUESTIONS,
)
from data.listing import Listing
from data.places import CityPlaces
from rag.guides import GuideSection
from ui.components.area_scores import render_area_breakdown, render_area_table
from utils.cache import AnswerCache, normalise

if TYPE_CHECKING:  # Slow to load, so the app imports these only when they are needed
    from agents.area_analyst import AreaAnswer
    from agents.tools.areas import AreaBook

SCOUT, AREAS, GUIDE = "Scout", "Area Analyst", "Guide"
_JOBS = {
    SCOUT: "Finds homes",
    AREAS: "Judges areas and what's near a home",
    GUIDE: "Answers questions about buying",
}
_EXAMPLES = {
    SCOUT: "Try: 2 BHK under 1.3 crore, somewhere quiet with a park",
    AREAS: "Try: Is Hebbal good for a family with children?",
    GUIDE: "Try: How much can a builder ask for before signing the agreement?",
}
_WAITING = {
    SCOUT: "Scout is searching…",
    AREAS: "Area Analyst is checking…",
    GUIDE: "Guide is reading…",
}
_FILTERS_WORK = "The filters on the left still work."
_NOTES = {
    SCOUT: "Scout is an AI and can make mistakes.",
    AREAS: "Area Analyst is an AI and can make mistakes. Volunteers make the map it uses, so a "
    "low score can mean that places are missing from the map.",
    GUIDE: "Guide is an AI and can make mistakes, so check its sources. This isn't legal, tax "
    "or financial advice.",
}
_PRIVACY = "Please don't type personal details: Google may use messages to improve its products."


@st.cache_resource(show_spinner=False)
def _get_index(_listings: list[Listing], city_id: str):
    from rag.guides import load_guides
    from rag.search import load_search_index

    return load_search_index(_listings, load_guides())


@st.cache_resource(show_spinner=False)
def _get_areas(_listings: list[Listing], city_id: str):
    from agents.tools.areas import AreaBook
    from data.places import load_city_places

    return AreaBook(load_city_places(city_id), _listings)


@st.cache_resource(show_spinner=False)
def _get_cache() -> AnswerCache:
    return AnswerCache(ANSWER_CACHE_SECONDS, ANSWER_CACHE_SIZE)


def show_filter_results() -> None:
    """Go back from Scout's homes to the ones chosen with the filters."""
    st.session_state.pop("scout_results", None)


def render_scout_bar(results: HomeResults) -> None:
    """Say that the homes below come from Scout, and offer a way back."""
    text, button = st.columns([4, 1], vertical_alignment="center")
    text.markdown(f"**Scout's search:** {format_filters(results.used)}")
    button.button("Clear search", on_click=show_filter_results, key="clear_scout")


def _ask(
    agent: str,
    question: str,
    earlier: list[dict],
    listings: list[Listing],
    city_id: str,
    city_name: str,
) -> dict:
    # Imported here because these are slow to load, and only the chat needs them.
    from agents.area_analyst import ask_area_analyst
    from agents.common import ChatTurn
    from agents.gemini import AgentError, Gemini, Reason
    from agents.guide import ask_guide
    from agents.runs import run_agent
    from agents.scout import ask_scout

    history = tuple(ChatTurn(m["role"], m["text"]) for m in earlier if not m.get("failed"))
    previous = st.session_state.get("scout_previous") if agent == SCOUT else None

    def ask(gemini: Gemini):
        if agent == AREAS:
            try:
                book = _get_areas(listings, city_id)
            except (OSError, ValueError) as error:
                raise AgentError("The saved places could not be read", Reason.NO_DATA) from error
            return ask_area_analyst(question, book, city_name, history, gemini)
        index = _get_index(listings, city_id)
        if agent == GUIDE:
            return ask_guide(question, index, history, gemini)
        return ask_scout(question, listings, index, city_name, history, previous, gemini)

    # The same words can mean something else later in a chat, so the chat is part of the key.
    search = (format_filters(previous.request), previous.preferences) if previous else ()
    key = (city_id, normalise(question), history, search)
    try:
        run = run_agent(agent, key, _get_cache(), ask)
    except AgentError as error:
        text = _explain_failure(agent, error.reason)
        return {"role": "assistant", "text": text, "failed": True}

    answer = run.answer
    if not run.cached:
        st.session_state.questions_asked = st.session_state.get("questions_asked", 0) + 1
    if agent == GUIDE:
        return {"role": "assistant", "text": answer.text, "sources": _source_lines(answer.sources)}
    if agent == AREAS:
        return _area_message(answer, _get_areas(listings, city_id), listings)
    if answer.results is not None:
        st.session_state.scout_results = answer.results
        st.session_state.scout_previous = answer.results
    return {"role": "assistant", "text": answer.text, "notices": _notices(answer.results)}


def _area_message(answer: AreaAnswer, book: AreaBook, listings: list[Listing]) -> dict:
    homes = {home.title: home.locality for home in listings if home.title in answer.homes}
    return {
        "role": "assistant",
        "text": answer.text,
        "notices": _sample_home_notice(answer.homes, listings),
        "breakdowns": [
            (score, [home for home, area in homes.items() if area == score.area])
            for score in answer.scores
        ],
        "compared": [book.scores[area] for area in answer.compared],
        "sources": [] if answer.declined else [_map_credit(book.city)],
    }


def _explain_failure(agent: str, reason: str) -> str:
    """Say what the visitor can do about it. The reasons are in agents/gemini.py."""
    if reason == "busy":
        return (
            f"{agent} is busy, because the free AI service has too many requests right now. "
            f"Please try again in a minute. {_FILTERS_WORK}"
        )
    if reason == "daily_limit":
        return (
            f"{agent} has used up today's free AI quota. It resets at "
            f"{quota_reset_time(datetime.now(ZoneInfo('UTC')))} India time. {_FILTERS_WORK}"
        )
    if reason == "not_set_up":
        return f"{agent} isn't set up on this site yet. {_FILTERS_WORK}"
    if reason == "no_data":
        return f"Area scores are not available right now. Please try again later. {_FILTERS_WORK}"
    return f"Something went wrong, so {agent} couldn't answer. {_FILTERS_WORK}"


def quota_reset_time(now: datetime) -> str:
    """Google resets daily quotas at midnight Pacific time. Return that in India time."""
    pacific = ZoneInfo("America/Los_Angeles")
    tomorrow = now.astimezone(pacific).date() + timedelta(days=1)
    reset = datetime.combine(tomorrow, time(), pacific).astimezone(ZoneInfo("Asia/Kolkata"))
    return f"{reset:%I:%M %p}".lstrip("0").lower()


def _notices(results: HomeResults | None) -> list[str]:
    """What the user must know about the search. Written by code, not by the AI."""
    if results is None:
        return []
    notices = [f"**Changed your search:** {change}." for change in results.changes]
    if results.not_filtered:
        notices.append(f"**Not checked:** {', '.join(results.not_filtered)}.")
    if not results.preferences_used:
        notices.append("Couldn't order these by your wishes, so the cheapest come first.")
    return notices


def _source_lines(sections: Sequence[GuideSection]) -> list[str]:
    """Where each part of an answer comes from, with links to the official pages."""
    return [
        f"[{number}] {section.heading} ({section.region}, checked "
        f"{section.checked.day} {section.checked:%b %Y}): "
        + ", ".join(f"[{source.name}]({source.url})" for source in section.sources)
        for number, section in enumerate(sections, start=1)
    ]


def _sample_home_notice(names: Sequence[str], listings: list[Listing]) -> list[str]:
    samples = [home.title for home in listings if home.is_sample and home.title in names]
    if not samples:
        return []
    verb = "is a sample home" if len(samples) == 1 else "are sample homes"
    return [f"{' and '.join(samples)} {verb}. The places around the map pin are real."]


def _map_credit(city: CityPlaces) -> str:
    checked = f"{city.source_date.day} {city.source_date:%b %Y}"
    return (
        f"Places from [© {city.source}]({city.source_url}), {checked}. Distances are straight "
        "lines from the home's map pin, or from the middle of the area."
    )


def _show_message(message: dict) -> None:
    with st.chat_message(message["role"]):
        st.markdown(message["text"])
        for notice in message.get("notices", []):
            st.info(notice, icon=":material/info:")
        for score, homes in message.get("breakdowns", []):
            render_area_breakdown(score, homes)
        if message.get("compared"):
            render_area_table(message["compared"])
        if message.get("sources"):
            st.caption("**Sources**  \n" + "  \n".join(message["sources"]))


def render_chat(listings: list[Listing], city_id: str, city_name: str) -> None:
    st.subheader("Ask our agents")
    # Until the Coordinator exists (Phase 7), the visitor chooses the agent.
    agent = st.radio(
        "Who do you want to ask?",
        options=list(_JOBS),
        captions=list(_JOBS.values()),
        horizontal=True,
        key="agent",
    )
    messages = st.session_state.setdefault("messages", {name: [] for name in _JOBS})[agent]
    chat = st.container(height=420) if messages else st.container()
    with chat:
        for message in messages:
            _show_message(message)
    # Inside a container, the box stays here instead of moving to the bottom of the page.
    questions_left = MAX_QUESTIONS - st.session_state.get("questions_asked", 0)
    question = st.container().chat_input(
        _EXAMPLES[agent] if questions_left > 0 else "No questions left for this visit",
        max_chars=MAX_QUESTION_LENGTH,
        key=f"question_{agent.lower().replace(' ', '_')}",
        disabled=questions_left <= 0,
    )
    if questions_left <= 0:
        st.info(
            f"You've asked {MAX_QUESTIONS} questions, which is the limit for one visit. It keeps "
            f"the free AI quota available for everyone. {_FILTERS_WORK}"
        )
    elif questions_left < MAX_QUESTIONS:
        plural = "" if questions_left == 1 else "s"
        st.caption(f"{questions_left} question{plural} left for this visit.")
    st.caption(f"{_NOTES[agent]} {_PRIVACY}")
    if question and question.strip():
        earlier = list(messages)
        messages.append({"role": "user", "text": question.strip()})
        with chat:
            _show_message(messages[-1])
            with st.chat_message("assistant"), st.spinner(_WAITING[agent]):
                reply = _ask(agent, question.strip(), earlier, listings, city_id, city_name)
        messages.append(reply)
        st.rerun()
