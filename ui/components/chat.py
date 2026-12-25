"""The chat box, where visitors choose to ask Scout or Guide."""

from collections.abc import Sequence

import streamlit as st

from agents.tools.homes import HomeResults, format_filters
from config.settings import MAX_QUESTION_LENGTH
from data.listing import Listing
from rag.guides import GuideSection

SCOUT, GUIDE = "Scout", "Guide"
_JOBS = {SCOUT: "Finds homes", GUIDE: "Answers questions about buying"}
_EXAMPLES = {
    SCOUT: "Try: 2 BHK under 1.3 crore, somewhere quiet with a park",
    GUIDE: "Try: How much can a builder ask for before signing the agreement?",
}
_WAITING = {SCOUT: "Scout is searching…", GUIDE: "Guide is reading…"}
_UNAVAILABLE = (
    "{agent} isn't available right now. The free AI service may be busy or out of its daily "
    "quota. The filters on the left still work."
)
_NOTES = {
    SCOUT: "Scout is an AI and can make mistakes.",
    GUIDE: "Guide is an AI and can make mistakes, so check its sources. This isn't legal, tax "
    "or financial advice.",
}
_PRIVACY = "Please don't type personal details: Google may use messages to improve its products."


@st.cache_resource(show_spinner=False)
def _get_index(_listings: list[Listing], city_id: str):
    from rag.guides import load_guides
    from rag.search import load_search_index

    return load_search_index(_listings, load_guides())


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
    from agents.common import AgentError, ChatTurn

    history = [ChatTurn(m["role"], m["text"]) for m in earlier if not m.get("failed")]
    try:
        index = _get_index(listings, city_id)
        if agent == GUIDE:
            return _ask_guide(question, index, history)
        return _ask_scout(question, index, history, listings, city_name)
    except AgentError:
        return {"role": "assistant", "text": _UNAVAILABLE.format(agent=agent), "failed": True}


def _ask_scout(question, index, history, listings: list[Listing], city_name: str) -> dict:
    from agents.scout import ask_scout

    answer = ask_scout(
        question,
        listings,
        index,
        city_name,
        history=history,
        previous=st.session_state.get("scout_previous"),
    )
    if answer.results is not None:
        st.session_state.scout_results = answer.results
        st.session_state.scout_previous = answer.results
    return {"role": "assistant", "text": answer.text, "notices": _notices(answer.results)}


def _ask_guide(question, index, history) -> dict:
    from agents.guide import ask_guide

    answer = ask_guide(question, index, history)
    return {"role": "assistant", "text": answer.text, "sources": _source_lines(answer.sources)}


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


def _show_message(message: dict) -> None:
    with st.chat_message(message["role"]):
        st.markdown(message["text"])
        for notice in message.get("notices", []):
            st.info(notice, icon=":material/info:")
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
    messages = st.session_state.setdefault("messages", {SCOUT: [], GUIDE: []})[agent]
    chat = st.container(height=320) if messages else st.container()
    with chat:
        for message in messages:
            _show_message(message)
    # Inside a container, the box stays here instead of moving to the bottom of the page.
    question = st.container().chat_input(
        _EXAMPLES[agent], max_chars=MAX_QUESTION_LENGTH, key=f"question_{agent.lower()}"
    )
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
