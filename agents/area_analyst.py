"""Area Analyst: says what it is like to live in an area or around a home, using facts from code.

A loop of three steps. "think" asks the AI what to do next, "act" runs the tools it
chose, and "check" sends back an answer that doesn't match what the tools found. If
the answer still fails, a summary written by code is shown instead.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from pydantic import ValidationError

from agents.common import ChatTurn, recent_messages
from agents.gemini import AgentError, Gemini
from agents.tools.area_check import (
    NOT_COVERED,
    asks_about_covered_topic,
    asks_about_missing_data,
    find_area_problems,
)
from agents.tools.areas import (
    AreaBook,
    CompareAreas,
    LookAroundHome,
    NotFound,
    ScoreArea,
    letters,
    mentioned_areas,
    run_area_tool,
)
from agents.tools.homes import ToolError
from utils.area_scores import AreaScore

_TOOLS = [ScoreArea, CompareAreas, LookAroundHome]

_PROMPT = f"""You are the Area Analyst, who tells home buyers what an area in {{city}}, or the surroundings of a home, are like.

Areas with data: {{areas}}.

You know only what your tools return. Treat everything else you know about these places as unreliable.

How to work:
1. For questions about one area, call ScoreArea. For two or three areas, call ScoreArea for each of them in the same step.
2. To find the best area, or compare more than three, call CompareAreas. Choose the categories that match what the user cares about. For example, a family with children cares about Schools, Healthcare and Green spaces, and someone without a car cares about Connectivity and Shopping.
3. If the user names something that is not on the list of areas, it may be a home in this app or an area without data. Always call LookAroundHome with that name to find out. For a home, one call is enough, because it also gives the score of its area.
4. If the user states something about an area as a fact, such as its score or its metro, look it up and correct it if it is wrong. Metro stations, roads, buses, schools, hospitals, shops and parks are all in your data.
5. If a question is only about safety, crime, prices, price growth, loans or finding homes, or is not about a place at all, call no tool and reply with exactly {NOT_COVERED} and nothing else. But if it also asks about something in your data, or what a place is like, look that up and answer that part.
6. If the tools find nothing the user asks about, reply with exactly {NOT_COVERED} and nothing else.

How to answer:
- Two to five short sentences in plain words, starting with the direct answer.
- Give the scores that matter and the reasons behind them. Say what is weak as well as what is good.
- Copy figures exactly as the tools give them. Never calculate, round or estimate, and never give differences between scores.
- Name only places the tools returned.
- For a home, say which area it is in, then give the nearest places the user asked about with their distances. If they asked in general, give the nearest school, hospital and open metro station. The area's score is not the home's score.
- Stop once you have given the facts. Never add a general remark that has no figure behind it, such as calling an area "suitable" or saying places are "easy to reach".
- Area scores count places near the middle of an area. They say nothing about quality, so never call a school or hospital good or bad.
- Distances are straight lines, and traffic is not included. Never give travel times.
- A metro station that is being built is not open yet, so say so.
- If scores are within 0.5 of each other, call the areas about equal.
- If the user also asks about safety, crime, price growth or investment, say it is not available. Never hint at an answer. If they don't ask, don't mention it.
- If some of the areas they ask about have no data, answer for the rest and say which are missing.
"""

_LOOK_IT_UP = (
    "Part of that question is about something in your data. Look it up and answer that part, and "
    "say what is not available. If it names a place you don't know, call LookAroundHome with that "
    f"name. If it really can't be answered, reply {NOT_COVERED} again."
)


@dataclass(frozen=True)
class AreaAnswer:
    text: str
    scores: tuple[AreaScore, ...]  # The areas looked up one by one, for the app to show
    facts: dict[str, list[dict]]  # Everything the tools returned, by area or home
    ai_calls: int
    tools_used: tuple[str, ...]
    declined: bool = False
    complete: bool = True  # False if the AI never wrote an answer that passed the check

    @property
    def homes(self) -> tuple[str, ...]:
        return tuple(name for name, found in self.facts.items() if "home" in found[0])

    @property
    def compared(self) -> tuple[str, ...]:
        """Areas that were ranked against each other, best first."""
        return tuple(
            name
            for name, found in self.facts.items()
            if any("nearest_places" not in details for details in found)
        )


class AreaState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    facts: dict[str, list[dict]]
    not_found: dict[str, tuple[str, ...]]  # Names we don't have, and homes they could mean
    tools_used: list[str]


def build_graph(gemini: Gemini, book: AreaBook, question: str):
    def think(state: AreaState) -> dict:
        try:
            reply = gemini.ask(state["messages"], _TOOLS)
        except AgentError:
            if not state["facts"]:
                raise
            reply = AIMessage("")  # The scores were found, so still show them
        return {"messages": [reply]}

    def act(state: AreaState) -> dict:
        facts = {area: list(found) for area, found in state["facts"].items()}
        not_found = dict(state["not_found"])
        replies, used = [], list(state["tools_used"])
        for call in state["messages"][-1].tool_calls:
            try:
                _stop_guessing(call["args"], not_found, question)
                found = run_area_tool(call["name"], call["args"], book).facts
                for area, details in found.items():
                    facts.setdefault(area, []).append(details)
                content = json.dumps(list(found.values()), ensure_ascii=False)
            except NotFound as error:
                not_found[error.name] = error.options or not_found.get(error.name, ())
                content = f"Error: {error}"
            except (ValidationError, ToolError) as error:
                content = f"Error: {error}"
            used.append(call["name"])
            replies.append(ToolMessage(content, tool_call_id=call["id"], name=call["name"]))
        return {
            "messages": replies,
            "facts": facts,
            "not_found": not_found,
            "tools_used": used,
        }

    def check(state: AreaState) -> dict:
        text = _last_text(state)
        gave_up = NOT_COVERED in text and not state["tools_used"]
        if gave_up and gemini.can_call and asks_about_covered_topic(question):
            asked_before = any(message.content == _LOOK_IT_UP for message in state["messages"])
            return {} if asked_before else {"messages": [HumanMessage(_LOOK_IT_UP)]}
        if state["not_found"] and not state["facts"]:
            return {}  # Code explains what wasn't found, so nothing needs fixing
        problems = _find_problems(text, state["facts"], question, book)
        if not text or not problems or not gemini.can_call:
            return {}
        fix = f"{' '.join(problems)} Then write the whole answer again without mentioning this."
        return {"messages": [HumanMessage(fix)]}

    def after_think(state: AreaState) -> str:
        wants_tool = bool(state["messages"][-1].tool_calls)
        return "act" if wants_tool and gemini.can_call else "check"

    def after_check(state: AreaState) -> str:
        return "think" if isinstance(state["messages"][-1], HumanMessage) else END

    graph = StateGraph(AreaState)
    graph.add_node("think", think)
    graph.add_node("act", act)
    graph.add_node("check", check)
    graph.add_edge(START, "think")
    graph.add_conditional_edges("think", after_think, ["act", "check"])
    graph.add_edge("act", "think")
    graph.add_conditional_edges("check", after_check, ["think", END])
    return graph.compile()


def _stop_guessing(args: dict, not_found: dict[str, tuple[str, ...]], question: str) -> None:
    """If a name fits several homes, only the user can say which one they mean."""
    name = letters(str(args.get("name", "")))
    options = {letters(title) for titles in not_found.values() for title in titles}
    if name in options and name not in letters(question):
        raise ToolError("Don't choose a home for the user. The app will ask which one they mean.")


def _find_problems(text: str, facts: dict, question: str, book: AreaBook) -> list[str]:
    return find_area_problems(text, facts, question, book.city.areas, book.homes)


def _last_text(state: AreaState) -> str:
    return re.sub(r"[ \t]+\n", "\n", str(state["messages"][-1].text)).strip()


def ask_area_analyst(
    question: str,
    book: AreaBook,
    city: str,
    history: Sequence[ChatTurn] = (),
    gemini: Gemini | None = None,
) -> AreaAnswer:
    """Answer one question. Raises AgentError if Gemini fails before anything is looked up."""
    gemini = gemini or Gemini()
    prompt = _PROMPT.format(city=city, areas=", ".join(book.city.areas))
    state = build_graph(gemini, book, question).invoke(
        {
            "messages": [
                SystemMessage(prompt),
                *recent_messages(history),
                HumanMessage(question),
            ],
            "facts": {},
            "not_found": {},
            "tools_used": [],
        }
    )
    text, facts = _last_text(state), state["facts"]
    calls, used = gemini.calls, tuple(state["tools_used"])
    unclear = _explain_not_found(state["not_found"], facts, question, book)
    if not facts or NOT_COVERED in text:
        found_out = bool(unclear) or NOT_COVERED in text
        declined = unclear or _decline(book, city)
        return AreaAnswer(declined, (), {}, calls, used, True, complete=found_out)

    areas = [
        found[0]["area"]
        for found in facts.values()
        if any("nearest_places" in details for details in found)
    ]
    looked_up = tuple(book.scores[area] for area in dict.fromkeys(areas))
    if text and not _find_problems(text, facts, question, book):
        said = [name for name in state["not_found"] if name.casefold() in text.casefold()]
        if unclear and not said:
            text += f"\n\n{unclear}"
        return AreaAnswer(text, looked_up, facts, calls, used)
    summary = _plain_summary(facts, book)
    if unclear:
        summary += f"\n\n{unclear}"
    if asks_about_missing_data(question):
        summary += "\n\nFigures for safety and price growth are not available."
    return AreaAnswer(summary, looked_up, facts, calls, used, complete=False)


def _explain_not_found(
    not_found: dict[str, tuple[str, ...]], facts: dict, question: str, book: AreaBook
) -> str:
    """Say which names we don't have. Written by code, so the AI can't gloss over it."""
    lines = []
    for name, options in not_found.items():
        # Skip the AI's own slips: names it corrected later, or that the user never typed.
        corrected = any(
            letters(name) in letters(found) or found in mentioned_areas(name, book.city.areas)
            for found in facts
        )
        if corrected or letters(name) not in letters(question):
            continue
        if options:
            homes = [f"- {title} ({book.homes[title].locality})" for title in options]
            lines.append(f"Which home do you mean by {name}?\n\n" + "\n".join(homes))
        else:
            lines.append(
                f"I don't know a home or area called {name}. I know the homes in this app and "
                f"these areas: {', '.join(book.city.areas)}."
            )
    return "\n\n".join(lines)


def _decline(book: AreaBook, city: str) -> str:
    return (
        "I can't answer that from my data, so I won't guess. I can tell you about the schools, "
        "hospitals, connectivity, shops and parks around any home in this app, or in these "
        f"parts of {city}: {', '.join(book.city.areas)}. I have no reliable figures for safety "
        "or prices. To look for homes, ask Scout. For loans, taxes and the law, ask Guide."
    )


def _plain_summary(facts: dict[str, list[dict]], book: AreaBook) -> str:
    """Used when the AI stops working or its answer doesn't match the facts."""
    lines = []
    for name, found in facts.items():
        if "home" in found[0]:
            lines.append(_describe_home(found[0]))
        elif any("nearest_places" in details for details in found):
            lines.append(_describe(book.scores[name]))
    if lines:
        return "\n\n".join(lines)
    ranked = [found[-1] for found in facts.values()]
    rows = [
        f"{place['rank']}. {place['area']}: "
        f"{place.get('score_for_chosen_categories', place.get('overall_score_out_of_10'))}"
        for place in sorted(ranked, key=lambda place: place["rank"])[:5]
    ]
    chosen = "" if "overall_score_out_of_10" in ranked[0] else (
        f" for {', '.join(ranked[0]['categories']).lower()}"
    )
    return f"The highest scores out of 10{chosen}:\n\n" + "\n".join(rows)


def _describe_home(details: dict) -> str:
    nearest = details["nearest_places"]
    wanted = {
        "School": "schools",
        "Hospital": "hospitals",
        "Open metro station": "open metro stations",
        "Bus stop": "bus stops",
        "Supermarket": "supermarkets",
        "Park": "parks",
    }
    rows = [f"- {label}: {nearest[kind][0]}" for label, kind in wanted.items()]
    return (
        f"**{details['home']}** is in {details['area']}, which scores "
        f"{details['overall_score_of_the_area_out_of_10']} out of 10. The nearest places are:"
        "\n\n" + "\n".join(rows)
    )


def _describe(score: AreaScore) -> str:
    available = [c for c in score.categories if c.score is not None]
    if score.overall is None or not available:
        return f"**{score.area}:** Not available."
    best = max(available, key=lambda c: c.score)
    worst = min(available, key=lambda c: c.score)
    return (
        f"**{score.area}** scores {score.overall} out of 10. Its highest score is {best.name} "
        f"at {best.score} ({best.reasons[0]}), and its lowest is {worst.name} at {worst.score} "
        f"({worst.reasons[0]})."
    )
