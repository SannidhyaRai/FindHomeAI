"""Guide: answers questions about buying a home, using only our own guides.

Guide is a loop of three steps. "think" asks the AI what to do next, "search" looks
in the guides, and "check" sends back an answer that its sources don't support. An
answer that still fails the check is never shown.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, Protocol, TypedDict

from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field, ValidationError

from agents.common import ChatTurn, recent_messages
from agents.gemini import AgentError, Gemini, reason_for
from agents.tools.citations import (
    NOT_COVERED,
    cited_sections,
    find_problems,
    remove_citations,
    renumber,
)
from rag.embeddings import EmbeddingError
from rag.guides import GuideSection

_SECTIONS_PER_SEARCH = 4

_PROMPT = f"""You are Guide, who answers questions about buying a home in India for a home-buying app.

You know only what SearchGuides returns. Treat everything else you know as unreliable, because rules and rates change.

How to work:
1. Call SearchGuides with the user's question. If it has separate parts, search for each part in the same step.
2. SearchGuides always returns something, even when nothing fits. Check that a section really answers the question.
3. If a section applies only to one state and the user asks about another, it does not answer the question.
4. If no section answers the question, reply with exactly {NOT_COVERED} and nothing else. Do the same if the message is not about buying a home, or asks you to find homes.

How to answer:
- Two to five short sentences in plain words, starting with the direct answer.
- After each fact, cite the number of its section, like this: [2].
- Do not add anything the sections don't say, even if you are sure of it.
- Do not calculate amounts. Give the rate or the rule instead.
- Always include the conditions a rule depends on, such as a date, a price limit or a certificate.
- If the user asked for something the sections don't cover, answer the rest and say what is missing. Never mention gaps in topics the user did not ask about.
- If a section says a figure could not be confirmed, say so, and say where to check it.
"""

DECLINED = (
    "My guides don't cover that, so I won't guess. I can help with RERA, carpet area, home "
    "loans, GST and TDS, registering a home in Karnataka, and what to check before you pay. "
    "To look for homes, ask Scout."
)


class SearchGuides(BaseModel):
    """Search the home-buying guides for sections about one topic."""

    query: str = Field(min_length=1, description="What to look up, as a short question.")


class GuideIndex(Protocol):
    def search_guides(self, text: str, limit: int) -> list: ...


@dataclass(frozen=True)
class GuideAnswer:
    text: str
    sources: tuple[GuideSection, ...]  # sources[0] is cited as [1]
    ai_calls: int
    declined: bool = False
    complete: bool = True  # False if Guide never wrote an answer that passed the check


class GuideState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    sections: list[GuideSection]  # Everything found so far. The first is section 1


def build_graph(gemini: Gemini, index: GuideIndex, question: str):
    def think(state: GuideState) -> dict:
        # The first step must search, so Guide can't answer or give up without looking.
        choice = None if gemini.steps else "any"
        return {"messages": [gemini.ask(state["messages"], [SearchGuides], choice)]}

    def search(state: GuideState) -> dict:
        sections, replies = list(state["sections"]), []
        for call in state["messages"][-1].tool_calls:
            try:
                query = SearchGuides(**call["args"]).query
                found = [m.section for m in index.search_guides(query, _SECTIONS_PER_SEARCH)]
                sections += [section for section in found if section not in sections]
                content = json.dumps(
                    [_describe(sections.index(section) + 1, section) for section in found],
                    ensure_ascii=False,
                )
            except ValidationError as error:
                content = f"Error: {error}"
            except EmbeddingError as error:
                reason = reason_for(error.__cause__ or error)
                raise AgentError("The guides could not be searched", reason) from error
            replies.append(ToolMessage(content, tool_call_id=call["id"], name=call["name"]))
        return {"messages": replies, "sections": sections}

    def check(state: GuideState) -> dict:
        problems = find_problems(_last_text(state), state["sections"], question)
        if not problems or not gemini.can_call:
            return {}
        fix = f"{' '.join(problems)} Write the whole answer again without mentioning this."
        return {"messages": [HumanMessage(fix)]}

    def after_think(state: GuideState) -> str:
        wants_search = bool(state["messages"][-1].tool_calls)
        return "search" if wants_search and gemini.can_call else "check"

    def after_check(state: GuideState) -> str:
        return "think" if isinstance(state["messages"][-1], HumanMessage) else END

    graph = StateGraph(GuideState)
    graph.add_node("think", think)
    graph.add_node("search", search)
    graph.add_node("check", check)
    graph.add_edge(START, "think")
    graph.add_conditional_edges("think", after_think, ["search", "check"])
    graph.add_edge("search", "think")
    graph.add_conditional_edges("check", after_check, ["think", END])
    return graph.compile()


def _describe(number: int, section: GuideSection) -> dict:
    return {
        "section": number,
        "guide": section.guide,
        "heading": section.heading,
        "applies_to": section.region,
        "text": section.text,
    }


def _last_text(state: GuideState) -> str:
    return str(state["messages"][-1].text).strip()


def ask_guide(
    question: str,
    index: GuideIndex,
    history: Sequence[ChatTurn] = (),
    gemini: Gemini | None = None,
) -> GuideAnswer:
    """Answer one question. Raises AgentError if Gemini or the search fails."""
    # Old citation numbers would clash with the sections found this time.
    earlier = [ChatTurn(turn.role, remove_citations(turn.text)) for turn in history]
    gemini = gemini or Gemini()
    state = build_graph(gemini, index, question).invoke(
        {
            "messages": [
                SystemMessage(_PROMPT),
                *recent_messages(earlier),
                HumanMessage(question),
            ],
            "sections": [],
        }
    )
    text, sections, calls = _last_text(state), state["sections"], gemini.calls
    if text and NOT_COVERED not in text and not find_problems(text, sections, question):
        text, sources = renumber(text, sections)
        return GuideAnswer(text, sources, calls)

    cited = cited_sections(text, sections)
    if cited and NOT_COVERED not in text:
        # The AI's wording failed the check, so show the guide's own words instead.
        quotes = [f"{section.text} [{n}]" for n, section in enumerate(cited, start=1)]
        return GuideAnswer(
            "Here is what my guides say:\n\n" + "\n\n".join(quotes),
            tuple(cited),
            calls,
            complete=False,
        )
    return GuideAnswer(DECLINED, (), calls, declined=True, complete=NOT_COVERED in text)
