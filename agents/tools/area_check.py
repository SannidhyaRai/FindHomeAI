"""Checks that the Area Analyst's answers come from what it looked up."""

import json
import re
from collections.abc import Iterable, Mapping

from agents.tools.areas import mentioned_areas

NOT_COVERED = "NOT_COVERED"  # What the Area Analyst replies when it has nothing to go on

_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_LIST_NUMBER = re.compile(r"^\s*\d+[.)]\s", re.MULTILINE)
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
# What can stand between a place's name and its distance: "X, which is located 0.4 km away".
_DISTANCE_AFTER_NAME = re.compile(
    r"[\s,(:\-–]*(?:(?:which|that|is|are|lies|located|situated|at|just|only|about|around|a|the|"
    r"distance|straight-line|of|jo|ki|hai|sirf|less|than)\s+)*(\d+(?:\.\d+)?)\s*km",
    re.IGNORECASE,
)
_COMPARES = re.compile(r"\b(vs|versus|than|compared|against)\b", re.IGNORECASE)
_NAME_IN_REASON = re.compile(r"(?: is |^|\| )([^|]+?)(?:, [\d.]+ km| metro station is being)")
_DISTANCE_IN_REASON = re.compile(r" is ([^|]+?), (\d+(?:\.\d+)?) km away")
_COVERED_TOPIC = re.compile(
    r"\b(schools?|hospitals?|healthcare|metro|bus(es)?|connect(ed|ivity)|shops?|shopping|malls?"
    r"|supermarkets?|parks?|green|live|living)\b",
    re.IGNORECASE,
)
_NO_DATA_TOPIC = re.compile(
    r"\b(un)?saf(e|er|est|ety)\b|\bcrimes?\b|\bsecur(e|ity)\b|\bappreciat\w+|\binvest\w*"
    r"|\bgrowth\b|\bresale\b",
    re.IGNORECASE,
)
# "Not available" is allowed, but "not safe" is a claim. Visitors also write in Hinglish.
_SAYS_NO_DATA = re.compile(
    r"\bunavailable\b|\bno\b[^.]*\b(data|figures?|information|details)\b"
    r"|(\bnot\b|n['’]t\b)[^.]*\b(available|included?|cover(ed)?|have|provided?|say|tell)\b"
    r"|\b(uplabdh|jaankari|jankari|data)\b[^.]*\bnahin?\b",
    re.IGNORECASE,
)
# Capitalised words that aren't places.
_COMMON = set(
    "area analyst ai bangalore bengaluru openstreetmap osm scout guide safety growth km i "
    "schools healthcare connectivity shopping green spaces overall not available metro".split()
)


def find_area_problems(
    answer: str,
    facts: Mapping[str, list[dict]],
    question: str,
    areas: Iterable[str],
    homes: Iterable[str] = (),
) -> list[str]:
    """Reasons not to show an answer, written for the AI to fix."""
    if NOT_COVERED in answer:
        return []
    areas = list(areas)
    if not facts:
        return [f"You looked nothing up. Use a tool first, or reply {NOT_COVERED}."]
    home_areas = {  # The area of each home that was looked up
        name: found[0]["area"] for name, found in facts.items() if "home" in found[0]
    }
    named_homes, rest = _take_homes(question, homes)
    skipped = [home for home in named_homes if home not in facts]
    skipped += [
        area
        for area in mentioned_areas(rest, areas)
        if area not in facts and area not in home_areas.values()
    ]
    if skipped:
        return [f"The user mentioned {', '.join(skipped)}. Look that up too."]

    told = {area: json.dumps(found, ensure_ascii=False) for area, found in facts.items()}
    everything = " ".join(told.values())
    guessed = [
        area for area in areas if area not in facts and area in answer and area not in everything
    ]
    if guessed:
        return [f"You never looked up {', '.join(guessed)}. Leave it out."]

    problems = []
    text = _LIST_NUMBER.sub("", answer.replace("**", ""))
    unknown = _unknown_names(text, f"{everything} {question} {' '.join(areas)}")
    if unknown:
        problems.append(f"These names are not in what you looked up: {', '.join(unknown)}.")

    places = _place_names(facts, areas)
    subject: list[str] = []
    for sentence in _SENTENCE.split(text):
        # Nexus Koramangala is a mall, so naming it doesn't mean the area Koramangala.
        plain = places.sub(" ", sentence) if places else sentence
        named, plain = _take_homes(plain, home_areas)
        for area in mentioned_areas(plain, areas):
            # "It is in Jayanagar" can be followed by facts about the home there.
            named += [area] if area in facts else []
            named += [home for home, place in home_areas.items() if place == area]
        # A sentence like "It has 25 hospitals" is about the area named before it.
        about = named or subject or list(facts)
        if _COMPARES.search(sentence):  # "HSR Layout is ahead for schools (8.9 vs 5.5)"
            about = list(dict.fromkeys(about + subject))
        allowed = _figures(" ".join(told[area] for area in about)) | _figures(question) | {10.0}
        invented = sorted(_figures(sentence) - allowed)
        if invented:
            figures = ", ".join(f"{figure:g}" for figure in invented)
            problems.append(
                f"In '{sentence.strip()}', {figures} is not a figure for that place. Use exact "
                "figures from the tools, and don't calculate or round."
            )
        problems += _wrong_distances(sentence, [facts[name] for name in about], areas)
        if _NO_DATA_TOPIC.search(sentence) and not _SAYS_NO_DATA.search(sentence):
            problems.append(
                "There is no data on safety, price growth or investment. Only say that it is "
                "not available."
            )
        subject = named or subject
    return list(dict.fromkeys(problems))


def _take_homes(text: str, homes: Iterable[str]) -> tuple[list[str], str]:
    """The homes named in a text, and the text without their names."""
    found = []
    for home in sorted(homes, key=len, reverse=True):
        text, count = re.subn(rf"\b{re.escape(home)}\b", " ", text, flags=re.IGNORECASE)
        if count:
            found.append(home)
    return found, text


def asks_about_covered_topic(question: str) -> bool:
    """Whether at least part of the question is about something in our data."""
    return bool(_COVERED_TOPIC.search(question))


def asks_about_missing_data(question: str) -> bool:
    """Whether the user asked about something we have no figures for, such as safety."""
    return bool(_NO_DATA_TOPIC.search(question))


def _wrong_distances(
    sentence: str, found: Iterable[list[dict]], areas: Iterable[str]
) -> list[str]:
    """Places given a distance that belongs to somewhere else nearby."""
    distances: dict[str, set[float]] = {}
    for details in (item for group in found for item in group):
        entries = [e for group in details.get("nearest_places", {}).values() for e in group]
        for category in details.get("categories", {}).values():
            if isinstance(category, dict):
                entries += [
                    f"{name}, {km} km" for name, km in _DISTANCE_IN_REASON.findall(
                        " | ".join(category["reasons"])
                    )
                ]
        for entry in entries:
            name, _, distance = entry.rpartition(", ")
            if name and name not in areas:  # Some stations share their area's name
                distances.setdefault(name, set()).update(_figures(distance))

    problems = []
    for name in sorted(distances, key=len, reverse=True):
        for match in re.finditer(re.escape(name), sentence, re.IGNORECASE):
            after = _DISTANCE_AFTER_NAME.match(sentence, match.end())
            if after and float(after[1]) not in distances[name]:
                right = " or ".join(f"{km:g}" for km in sorted(distances[name]))
                problems.append(f"{name} is {right} km away, not {after[1]} km.")
        sentence = re.sub(re.escape(name), " ", sentence, flags=re.IGNORECASE)
    return problems


def _place_names(facts: Mapping[str, list[dict]], areas: list[str]) -> re.Pattern | None:
    """Matches places that have an area's name inside their own."""
    names = set()
    for details in (item for found in facts.values() for item in found):
        nearest = details.get("nearest_places", {}).values()
        names |= {entry.rsplit(", ", 1)[0] for group in nearest for entry in group}
        for category in details.get("categories", {}).values():
            if isinstance(category, dict):
                names |= set(_NAME_IN_REASON.findall(" | ".join(category["reasons"])))
    longer = [name for name in names if mentioned_areas(name, areas) and name not in areas]
    longer.sort(key=len, reverse=True)
    return re.compile("|".join(map(re.escape, longer)), re.IGNORECASE) if longer else None


def _figures(text: str) -> set[float]:
    return {float(number) for number in _NUMBER.findall(text.replace(",", ""))}


def _unknown_names(text: str, evidence: str) -> list[str]:
    """Capitalised words inside sentences that appear nowhere in the evidence."""
    known = _COMMON | {word.casefold() for word in _WORD.findall(evidence)}
    unknown = []
    for sentence in _SENTENCE.split(text):
        words = _WORD.findall(sentence)
        for word in words[1:]:  # The first word always has a capital
            plain = re.sub(r"['’]s$", "", word).casefold()
            if word[0].isupper() and plain not in known and word.casefold() not in known:
                unknown.append(word)
    return list(dict.fromkeys(unknown))
