"""Measure how often search finds the right result in its top 3.

This calls Gemini, so run it by hand: python -m evals.run_search
"""

import json
from pathlib import Path

from config.settings import DEFAULT_CITY
from data.loader import load_sample_listings
from rag.embeddings import as_query, embed
from rag.guides import load_guides
from rag.index import index_texts, load_index
from rag.search import SearchIndex

CASES = Path(__file__).with_name("search_cases.json")
RESULTS = Path(__file__).with_name("search_results.json")
TARGET = 0.9
TOP = 3


def main() -> None:
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    questions = [case["question"] for group in cases.values() for case in group]
    vectors = dict(zip(questions, embed([as_query(q) for q in questions]), strict=True))

    listings, sections = load_sample_listings(DEFAULT_CITY), load_guides()
    saved = load_index(index_texts(listings, sections))
    index = SearchIndex(listings, sections, saved, embed_text=vectors.__getitem__)
    searches = {
        "guides": lambda q: [(m.section.id, m.similarity) for m in index.search_guides(q, TOP)],
        "homes": lambda q: [(m.listing.title, m.similarity) for m in index.search_homes(q, limit=TOP)],
    }

    report = {}
    for name, group in cases.items():
        misses, first = [], 0
        for case in group:
            found = searches[name](case["question"])
            titles = [title for title, _ in found]
            first += titles[0] in case["expected"]
            if not set(titles) & set(case["expected"]):
                misses.append({"question": case["question"], "found": titles})
        score = 1 - len(misses) / len(group)
        report[name] = {
            "questions": len(group),
            "right_in_top_3": round(score, 3),
            "right_first": round(first / len(group), 3),
            "target": TARGET,
            "passed": score >= TARGET,
            "misses": misses,
        }
    RESULTS.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
