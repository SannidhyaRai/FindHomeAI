"""Compares Scout's search with the numbers and localities the user typed.

The AI sometimes drops a limit or changes a number. This catches the clear cases,
so the AI can correct itself before any homes are shown.
"""

import re
from collections.abc import Iterable

from agents.tools.homes import SearchHomes
from config.settings import CRORE, LAKH
from utils.filters import BHK_AND_ABOVE, ListingFilters

_BHK = re.compile(r"(?<![\d.])(\d{1,2})\s*\+?\s*-?\s*(?:bhk|bed(?:room)?s?)\b", re.IGNORECASE)
_AT_LEAST = re.compile(
    r"\+|at ?least|or more|more than|above|minimum|bigger|larger|upwards", re.IGNORECASE
)
_PRICE = re.compile(r"(\d+(?:\.\d+)?)\s*(crores?|cr|lakhs?|lacs?|l)\b", re.IGNORECASE)
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def find_mismatches(
    question: str,
    args: SearchHomes,
    localities: Iterable[str] = (),
    previous: ListingFilters | None = None,
) -> list[str]:
    """Clear differences between the message and the search, written for the AI to fix."""
    text = question.replace(",", "")
    problems = []

    sizes = {min(int(size), BHK_AND_ABOVE) for size in _BHK.findall(text) if int(size) > 0}
    if sizes and not sizes & set(args.bhk):
        problems.append(f"The user mentioned {_join(sizes)} BHK, but bhk is {args.bhk}.")
    elif sizes and set(args.bhk) - sizes and not _AT_LEAST.search(text) and len(sizes) == 1:
        problems.append(f"The user asked for {_join(sizes)} BHK only, but bhk is {args.bhk}.")

    if _PRICE.search(text):
        limits = [limit for limit in (args.min_price_lakh, args.max_price_lakh) if limit]
        if not limits:
            problems.append("The user mentioned a price, but there is no price limit.")
        allowed = _possible_prices(text)
        if previous is not None:
            allowed |= {previous.min_price, previous.max_price}
        for limit in limits:
            if round(limit * LAKH) not in allowed:
                problems.append(f"The user never mentioned {limit:g} lakh.")

    chosen = {name.strip().casefold() for name in args.localities}
    for name in sorted(localities):
        # People shorten names, so "hsr" is enough to mean HSR Layout.
        mentioned = re.search(rf"\b{re.escape(name.split()[0])}\b", text, re.IGNORECASE)
        if mentioned and name.casefold() not in chosen:
            problems.append(f"The user mentioned {name}, but it is not in localities.")
    return problems


def _possible_prices(text: str) -> set[int | None]:
    """Every price the numbers could mean. In '1 to 2 crore' the 1 has no unit of its own."""
    numbers = [float(number) for number in _NUMBER.findall(text)]
    return {round(number * unit) for number in numbers for unit in (LAKH, CRORE, 1)}


def _join(sizes: set[int]) -> str:
    return " and ".join(str(size) for size in sorted(sizes))
