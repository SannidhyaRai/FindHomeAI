"""The chat box for Scout."""

import streamlit as st

from agents.tools.homes import HomeResults, format_filters
from config.settings import MAX_QUESTION_LENGTH
from data.listing import Listing

_UNAVAILABLE = (
    "Scout isn't available right now. The free AI service may be busy or out of its daily "
    "quota. The filters on the left still work."
)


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


def _ask(question: str, listings: list[Listing], city_id: str, city_name: str) -> dict:
    # Imported here because these are slow to load, and only the chat needs them.
    from agents.scout import ChatTurn, ScoutError, ask_scout

    earlier = st.session_state.scout_messages[:-1]
    try:
        answer = ask_scout(
            question,
            listings,
            _get_index(listings, city_id),
            city_name,
            history=[ChatTurn(m["role"], m["text"]) for m in earlier if not m.get("failed")],
            previous=st.session_state.get("scout_previous"),
        )
    except ScoutError:
        return {"role": "assistant", "text": _UNAVAILABLE, "failed": True}

    if answer.results is not None:
        st.session_state.scout_results = answer.results
        st.session_state.scout_previous = answer.results
    return {"role": "assistant", "text": answer.text, "notices": _notices(answer.results)}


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


def _show_message(message: dict) -> None:
    with st.chat_message(message["role"]):
        st.markdown(message["text"])
        for notice in message.get("notices", []):
            st.info(notice, icon=":material/info:")


def render_scout_chat(listings: list[Listing], city_id: str, city_name: str) -> None:
    messages = st.session_state.setdefault("scout_messages", [])
    st.subheader("Ask Scout")
    chat = st.container(height=320) if messages else st.container()
    with chat:
        for message in messages:
            _show_message(message)
    # Inside a container, the box stays here instead of moving to the bottom of the page.
    question = st.container().chat_input(
        "Try: 2 BHK under 1.3 crore, somewhere quiet with a park",
        max_chars=MAX_QUESTION_LENGTH,
        key="scout_question",
    )
    st.caption(
        "Scout is an AI and can make mistakes. Please don't type personal details: Google may "
        "use messages to improve its products."
    )
    if question and question.strip():
        messages.append({"role": "user", "text": question.strip()})
        with chat:
            _show_message(messages[-1])
            with st.chat_message("assistant"), st.spinner("Scout is searching…"):
                reply = _ask(question.strip(), listings, city_id, city_name)
        messages.append(reply)
        st.rerun()
