"""Scout: finds homes that fit a request written in plain language.

Scout is a loop of two steps. "think" asks the AI what to do next, and "act" runs
the tools it chose. The loop ends when the AI answers or reaches the call cap.
"""

import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from operator import add
from typing import Annotated, Any, NamedTuple, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from pydantic import ValidationError

from agents.tools.homes import (
    HomeIndex,
    HomeResults,
    SearchHomes,
    ToolError,
    WidenSearch,
    describe,
    format_filters,
    search_homes,
    widen_search,
)
from agents.tools.request_check import find_mismatches
from config.settings import CHAT_MODEL, MAX_AI_CALLS, MIN_MATCHES, get_google_api_key
from data.listing import Listing

logger = logging.getLogger(__name__)

_TOOLS = [SearchHomes, WidenSearch]
_HISTORY_LENGTH = 6  # Earlier messages sent along with a question

_PROMPT = """You are Scout, who finds homes for sale in {city} for a home-buying app.

Localities with homes: {localities}.

How to work:
1. If the user wants to see or find homes, call SearchHomes once, with exactly the limits they gave. Never guess a limit they did not give, and never loosen one.
2. If fewer than {min_matches} homes fit and ways_to_widen has options, always call WidenSearch once before answering. Pick the smallest change that helps and best suits the user. Never change a limit they said is firm.
3. Then answer.

How to answer:
- Two to four short sentences in plain words. The app already shows every home as a card, so do not list them all. Point out one or two that suit the user best and say why.
- Use only facts from the tool results. Never invent or work out prices, distances or features. If a detail is missing, say it is not available.
- Do not call a home larger, cheaper or closer than another unless the results show it.
- If something was widened, say what changed. If a home is outside the request, say so.
- If the user asked for something in not_filtered, say you could not filter by it.
- If the user wants homes outside {city}, or in a mix of cities, say this app only covers {city} for now, and do not search.
- If the message is not about finding homes, do not search. Say you only find homes. Do not answer questions about loans, taxes, law or the buying process.
- These are sample homes, so never suggest that one can really be bought or visited.
{previous}"""


class ScoutError(Exception):
    """Scout could not answer, for example because Gemini is busy or the quota ran out."""


class ChatTurn(NamedTuple):
    role: str  # "user" or "assistant"
    text: str


@dataclass(frozen=True)
class ScoutAnswer:
    text: str
    results: HomeResults | None  # None when Scout did not search
    ai_calls: int
    tools_used: tuple[str, ...]


class ScoutState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    ai_calls: int
    results: HomeResults | None
    tools_used: Annotated[list[str], add]


def make_model() -> ChatGoogleGenerativeAI:
    api_key = get_google_api_key()
    if api_key is None:
        raise ScoutError("GOOGLE_API_KEY is not set")
    # max_retries=1 means a single attempt, so no hidden calls use up the quota.
    return ChatGoogleGenerativeAI(model=CHAT_MODEL, api_key=api_key, max_retries=1, timeout=30)


def build_graph(
    model: Any,
    listings: Sequence[Listing],
    index: HomeIndex,
    question: str,
    previous: HomeResults | None = None,
):
    localities = {listing.locality for listing in listings}
    with_tools = model.bind_tools(_TOOLS)
    must_answer = model.bind_tools(_TOOLS, tool_choice="none")

    def think(state: ScoutState) -> dict:
        calls = state["ai_calls"] + 1
        chat = must_answer if calls >= MAX_AI_CALLS else with_tools
        try:
            reply = chat.invoke(state["messages"])
        except Exception as error:
            logger.warning("Scout's AI call %d failed: %s", calls, type(error).__name__)
            if state["results"] is None:
                raise ScoutError("Gemini could not be reached") from error
            reply = AIMessage("")  # The search worked, so still show its homes
        return {"messages": [reply], "ai_calls": calls}

    def act(state: ScoutState) -> dict:
        results, replies, used = state["results"], [], []
        for call in state["messages"][-1].tool_calls:
            try:
                # Checked at most twice, so a wrong guess here can't block Scout.
                if call["name"] == SearchHomes.__name__ and len(state["tools_used"]) < 2:
                    _check_search(call["args"], question, localities, previous)
                results = _run_tool(call["name"], call["args"], results, listings, index)
                content = json.dumps(describe(results, listings), ensure_ascii=False)
            except (ValidationError, ToolError) as error:
                content = f"Error: {error}"
            used.append(call["name"])
            replies.append(ToolMessage(content, tool_call_id=call["id"], name=call["name"]))
        return {"messages": replies, "results": results, "tools_used": used}

    def next_step(state: ScoutState) -> str:
        wants_tool = bool(state["messages"][-1].tool_calls)
        return "act" if wants_tool and state["ai_calls"] < MAX_AI_CALLS else END

    graph = StateGraph(ScoutState)
    graph.add_node("think", think)
    graph.add_node("act", act)
    graph.add_edge(START, "think")
    graph.add_conditional_edges("think", next_step, ["act", END])
    graph.add_edge("act", "think")
    return graph.compile()


def _check_search(
    args: dict, question: str, localities: set[str], previous: HomeResults | None
) -> None:
    problems = find_mismatches(
        question, SearchHomes(**args), localities, previous.request if previous else None
    )
    if problems:
        raise ToolError(
            " ".join(problems) + " Call SearchHomes again with exactly what the user asked for."
        )


def _run_tool(
    name: str,
    args: dict,
    results: HomeResults | None,
    listings: Sequence[Listing],
    index: HomeIndex,
) -> HomeResults:
    if name == SearchHomes.__name__:
        if results is not None:
            # Otherwise the AI could loosen the request without it being recorded.
            raise ToolError("You already searched. Use WidenSearch to loosen it, or answer.")
        return search_homes(SearchHomes(**args), listings, index)
    if name == WidenSearch.__name__:
        if results is None:
            raise ToolError("Call SearchHomes first.")
        return widen_search(WidenSearch(**args), results, listings, index)
    raise ToolError(f"There is no tool called {name}.")


def ask_scout(
    question: str,
    listings: Sequence[Listing],
    index: HomeIndex,
    city: str,
    history: Sequence[ChatTurn] = (),
    previous: HomeResults | None = None,
    model: Any = None,
) -> ScoutAnswer:
    """Answer one message. Raises ScoutError if Gemini fails before any homes are found."""
    prompt = _PROMPT.format(
        city=city,
        localities=", ".join(sorted({listing.locality for listing in listings})),
        min_matches=MIN_MATCHES,
        previous=_describe_previous(previous),
    )
    earlier = [
        HumanMessage(turn.text) if turn.role == "user" else AIMessage(turn.text)
        for turn in history[-_HISTORY_LENGTH:]
    ]
    state = build_graph(model or make_model(), listings, index, question, previous).invoke(
        {
            "messages": [SystemMessage(prompt), *earlier, HumanMessage(question)],
            "ai_calls": 0,
            "results": None,
            "tools_used": [],
        }
    )
    results = state["results"]
    text = str(state["messages"][-1].text).strip()
    if not text:
        if results is None:
            raise ScoutError("Gemini gave an empty answer")
        text = _plain_summary(results)
    return ScoutAnswer(text, results, state["ai_calls"], tuple(state["tools_used"]))


def _describe_previous(previous: HomeResults | None) -> str:
    if previous is None:
        return ""
    wishes = f" Wishes: {previous.preferences}." if previous.preferences else ""
    return (
        f"\nThe user's last search was: {format_filters(previous.request)}.{wishes} "
        "If the new message changes that search, call SearchHomes with the limits that still "
        "apply plus the change. If it starts a new search, ignore the last one."
    )


def _plain_summary(results: HomeResults) -> str:
    """Used when the AI stops working after the search has finished."""
    count = len(results.listings)
    if count == 0:
        return "No homes match that. Try a higher budget or more localities."
    return f"I found {count} {'home' if count == 1 else 'homes'}. See the cards below."
