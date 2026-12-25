"""Checks that Guide's answers come from the guide sections it cites."""

import re
from collections.abc import Sequence

from rag.guides import GuideSection

NOT_COVERED = "NOT_COVERED"  # What Guide replies when its guides have no answer

_CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_LIST_NUMBER = re.compile(r"^\s*\d+[.)]\s", re.MULTILINE)


def cited_numbers(answer: str) -> list[int]:
    """The section numbers an answer cites, in order, without repeats."""
    found = [int(n) for group in _CITATION.findall(answer) for n in group.split(",")]
    return list(dict.fromkeys(found))


def cited_sections(answer: str, sections: Sequence[GuideSection]) -> list[GuideSection]:
    return [sections[n - 1] for n in cited_numbers(answer) if 1 <= n <= len(sections)]


def remove_citations(answer: str) -> str:
    return re.sub(rf"\s*{_CITATION.pattern}", "", answer)


def find_problems(answer: str, sections: Sequence[GuideSection], question: str) -> list[str]:
    """Reasons not to show an answer, written for the AI to fix."""
    if NOT_COVERED in answer:
        return []
    numbers = cited_numbers(answer)
    if not numbers:
        return [f"The answer cites no section. Cite one, or reply {NOT_COVERED}."]
    unknown = [str(n) for n in numbers if not 1 <= n <= len(sections)]
    if unknown:
        return [f"There is no section {', '.join(unknown)}."]

    evidence = " ".join(
        f"{section.guide} {section.heading} {section.text}"
        for section in cited_sections(answer, sections)
    )
    allowed = _figures(evidence) | _figures(question)
    text = _LIST_NUMBER.sub("", remove_citations(answer))
    invented = sorted(_figures(text) - allowed)
    if invented:
        return [
            f"These figures are not in the cited sections: {', '.join(map(str, invented))}. "
            "Remove them. Do not calculate anything."
        ]
    return []


def _figures(text: str) -> set[float]:
    return {float(number) for number in _NUMBER.findall(text.replace(",", ""))}


def renumber(
    answer: str, sections: Sequence[GuideSection]
) -> tuple[str, tuple[GuideSection, ...]]:
    """Number the cited sections 1, 2, 3 in the order the reader meets them."""
    order = cited_numbers(answer)

    def replace(match: re.Match) -> str:
        new = sorted({order.index(int(n)) + 1 for n in match[1].split(",")})
        return "".join(f"[{n}]" for n in new)

    return _CITATION.sub(replace, answer), tuple(sections[n - 1] for n in order)
