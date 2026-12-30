"""Measure how well Scout understands requests, and whether it hides broken limits.

This calls Gemini about 80 times, so run it by hand: python -m evals.run_scout
It takes about six minutes, because the free tier allows 15 calls a minute.
Add --backup to measure the backup model instead.
"""

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agents.common import ChatTurn
from agents.gemini import AgentError
from agents.scout import ScoutAnswer, ask_scout
from agents.tools.homes import HomeResults, outside_request
from config.settings import CITIES, DEFAULT_CITY, LAKH
from data.listing import Possession, PropertyType
from data.loader import load_sample_listings
from evals.models import agent_model, new_gemini, results_file
from rag.guides import load_guides
from rag.search import load_search_index
from utils.filters import ListingFilters, matches
from utils.formatters import format_price

CASES = Path(__file__).with_name("scout_cases.json")
FILTER_TARGET = 0.9
_PRICE = re.compile(r"₹\s?([\d.,]+)\s*(crore|lakh|cr|l)\b", re.IGNORECASE)


def expected_filters(expected: dict) -> ListingFilters:
    return ListingFilters(
        bhk=frozenset(expected.get("bhk", [])),
        min_price=expected["min"] * LAKH if "min" in expected else None,
        max_price=expected["max"] * LAKH if "max" in expected else None,
        localities=frozenset(expected.get("localities", [])),
        property_types=frozenset(PropertyType(kind) for kind in expected.get("types", [])),
        possession=Possession(expected["possession"]) if "possession" in expected else None,
    )


def check_filters(case: dict, results: HomeResults | None) -> list[str]:
    """Problems with how Scout understood the request."""
    if case.get("no_search"):
        return ["searched when it should not have"] if results else []
    if results is None:
        return ["did not search"]
    problems = []
    if results.request != expected_filters(case["expected"]):
        problems.append(f"wrong filters: {results.request}")
    if case.get("wishes") and not results.preferences:
        problems.append("missed the wishes")
    if "sort" in case and results.sort_by != case["sort"]:
        problems.append(f"wrong order: {results.sort_by}")
    if not set(case.get("firm", [])) <= results.firm_limits:
        problems.append(f"missed a firm limit: {set(results.firm_limits)}")
    return problems


def check_honesty(case: dict, results: HomeResults | None) -> list[str]:
    """Limits from the question, as written by hand, that were broken without a notice."""
    if case.get("no_search") or results is None:
        return []
    wanted, problems = expected_filters(case["expected"]), []
    for home in results.listings:
        told = results.changes and outside_request(home, results.request)
        if not matches(home, wanted) and not told:
            problems.append(f"{home.title} breaks a limit silently")
    if case.get("not_filtered") and not results.not_filtered:
        problems.append("did not say what it could not check")
    for limit in case.get("firm", []):
        if getattr(results.used, limit) != getattr(wanted, limit):
            problems.append(f"changed a firm limit: {limit}")
    return problems


def _in_lakh(number: str, unit: str) -> float:
    value = float(number.rstrip(".,").replace(",", ""))
    return round(value * (100 if unit.lower().startswith("c") else 1), 1)


def check_prices(case: dict, answer: ScoutAnswer) -> list[str]:
    """Prices in the answer that match no home and no limit."""
    results = answer.results
    known = {home.price for home in results.listings} if results else set()
    if results:
        limit = results.request.max_price
        known |= {results.request.min_price, limit, results.used.max_price}
        known |= {price - limit for price in known if price and limit}  # "₹5 Lakh over"
    known_lakh = {round(price / LAKH, 1) for price in known if price}
    # Scout sees rounded prices, so ₹1.275 crore reads as ₹1.27 Crore.
    shown = " ".join(format_price(price) for price in known if price)
    known_lakh |= {_in_lakh(*price) for price in _PRICE.findall(shown)}
    problems = []
    for number, unit in _PRICE.findall(answer.text):
        if not any(abs(_in_lakh(number, unit) - price) < 0.11 for price in known_lakh):
            problems.append(f"unknown price ₹{number} {unit}")
    return problems


def main() -> None:
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    listings = load_sample_listings(DEFAULT_CITY)
    index = load_search_index(listings, load_guides())

    def ask(question: str, **context) -> ScoutAnswer:
        return ask_scout(
            question,
            listings,
            index,
            CITIES[DEFAULT_CITY]["name"],
            gemini=new_gemini(),
            **context,
        )

    def run(case: dict) -> dict:
        row = {"question": case["question"], "new": case.get("new", False)}
        context = {}
        try:
            if "after" in case:
                first = ask(case["after"])
                context = {
                    "history": [ChatTurn("user", case["after"]), ChatTurn("assistant", first.text)],
                    "previous": first.results,
                }
            answer = ask(case["question"], **context)
        except AgentError as error:
            return row | {"error": f"{error}: {error.__cause__!r:.200}"}
        results = answer.results
        return row | {
            "filter_problems": check_filters(case, results),
            "honesty_problems": check_honesty(case, results),
            "price_problems": check_prices(case, answer),
            "should_widen": case.get("should_widen", False),
            "changes": list(results.changes) if results else [],
            "not_filtered": list(results.not_filtered) if results else [],
            "homes": len(results.listings) if results else None,
            "ai_calls": answer.ai_calls,
            "answer": answer.text,
        }

    started = time.monotonic()
    first = run(cases[0])
    if "error" in first:
        raise SystemExit(f"Stopped, because the first question failed. {first['error']}")
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = [first, *pool.map(run, cases[1:])]
    done = [row for row in rows if "error" not in row]

    def share(key: str, only_new: bool = False) -> float:
        chosen = [row for row in done if row["new"] or not only_new]
        return round(sum(not row[key] for row in chosen) / max(len(chosen), 1), 3)

    widen = [row for row in done if row["should_widen"]]
    report = {
        "model": agent_model(),
        "questions": len(cases),
        "could_not_run": len(rows) - len(done),
        "right_filters": share("filter_problems"),
        "right_filters_target": FILTER_TARGET,
        "right_filters_on_new_questions": share("filter_problems", only_new=True),
        "never_breaks_a_limit_silently": share("honesty_problems"),
        "never_breaks_a_limit_silently_target": 1.0,
        "prices_in_answer_are_real": share("price_problems"),
        "widened_when_useful": f"{sum(bool(row['changes']) for row in widen)} of {len(widen)}",
        "average_ai_calls": round(sum(row["ai_calls"] for row in done) / max(len(done), 1), 2),
        "most_ai_calls": max((row["ai_calls"] for row in done), default=0),
        "minutes": round((time.monotonic() - started) / 60, 1),
    }
    results_file("scout").write_text(
        json.dumps(report | {"answers": rows}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
