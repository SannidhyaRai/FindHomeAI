"""Measure whether Guide's answers are right, supported by their sources, and declined when they should be.

This calls Gemini about 55 times, plus 20 on a second model that judges the answers,
so run it by hand: python -m evals.run_guide
It takes about five minutes, because the free tier allows 15 calls a minute.

If Gemini was too busy for some questions, add --retry-failed to run only those again.
Don't use it after changing Guide, because it keeps the earlier answers.
Add --backup to measure the backup model instead.
"""

import json
import re
import sys
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agents.common import ChatTurn
from agents.gemini import AgentError
from agents.guide import GuideAnswer, ask_guide
from config.settings import DEFAULT_CITY
from data.loader import load_sample_listings
from evals.judge import JUDGE_MODEL, find_unsupported, get_judge
from evals.models import agent_model, new_gemini, results_file
from rag.guides import GuideSection, load_guides
from rag.search import load_search_index

CASES = Path(__file__).with_name("guide_cases.json")
RESULTS = results_file("guide")


def describe(sections: Sequence[GuideSection]) -> str:
    return "\n\n".join(
        f"[{n}] {s.guide}: {s.heading} (applies to {s.region}). {s.text}"
        for n, s in enumerate(sections, start=1)
    )


def main() -> None:
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    sections = load_guides()
    index = load_search_index(load_sample_listings(DEFAULT_CITY), sections)
    judge = get_judge()

    def ask(case: dict) -> GuideAnswer:
        history = []
        if "after" in case:
            first = ask_guide(case["after"], index, gemini=new_gemini())
            history = [ChatTurn("user", case["after"]), ChatTurn("assistant", first.text)]
        return ask_guide(case["question"], index, history, new_gemini())

    earlier = {}
    if "--retry-failed" in sys.argv:
        saved = json.loads(RESULTS.read_text(encoding="utf-8"))
        earlier = {
            row["question"]: row
            for row in saved["covered"] + saved["not_covered"]
            if "error" not in row and "judge_error" not in row
        }

    def run(case: dict) -> dict:
        if case["question"] in earlier:
            return earlier[case["question"]]
        row = {"question": case["question"]}
        try:
            answer = ask(case)
        except AgentError as error:
            return row | {"error": f"{error}: {error.__cause__!r:.200}"}
        row |= {
            "declined": answer.declined,
            "ai_calls": answer.ai_calls,
            "sources": [section.id for section in answer.sources],
            "answer": answer.text,
        }
        if "facts" not in case or answer.declined:
            return row
        row["right_source"] = bool(set(row["sources"]) & set(case["sections"]))
        row["missing_facts"] = [
            fact for fact in case["facts"] if not re.search(fact, answer.text, re.IGNORECASE)
        ]
        try:
            row["unsupported_claims"] = find_unsupported(
                judge, case["question"], describe(answer.sources), answer.text
            )
        except Exception as error:
            row["judge_error"] = f"{error!r:.200}"
        return row

    def judge_catches(case: dict) -> bool:
        cited = [section for section in sections if section.id in case["sections"]]
        return bool(find_unsupported(judge, case["question"], describe(cited), case["answer"]))

    started = time.monotonic()
    first = run(cases["covered"][0])
    if "error" in first or "judge_error" in first:
        raise SystemExit(f"Stopped, because the first question failed. {first}")
    with ThreadPoolExecutor(max_workers=6) as pool:
        covered = [first, *pool.map(run, cases["covered"][1:])]
        not_covered = list(pool.map(run, cases["not_covered"]))
        caught = list(pool.map(judge_catches, cases["wrong_answers"]))

    rows = covered + not_covered
    done = [row for row in rows if "error" not in row]
    judged = [row for row in covered if "unsupported_claims" in row]
    answered = [row for row in covered if "missing_facts" in row]

    def share(rows_that_pass: list, out_of: list) -> float:
        return round(len(rows_that_pass) / max(len(out_of), 1), 3)

    report = {
        "model": agent_model(),
        "judge": JUDGE_MODEL,
        "covered_questions": len(covered),
        "uncovered_questions": len(not_covered),
        "could_not_run": len(rows) - len(done),
        "could_not_judge": len(answered) - len(judged),
        "supported_by_sources": share([r for r in judged if not r["unsupported_claims"]], judged),
        "supported_by_sources_target": 0.9,
        "judge_catches_wrong_answers": f"{sum(caught)} of {len(caught)}",
        "declines_uncovered_questions": share(
            [r for r in not_covered if r.get("declined")], not_covered
        ),
        "declines_uncovered_questions_target": 1.0,
        "covered_questions_answered_correctly": share(
            [r for r in answered if r["right_source"] and not r["missing_facts"]], covered
        ),
        "average_ai_calls": round(sum(r["ai_calls"] for r in done) / max(len(done), 1), 2),
        "most_ai_calls": max((r["ai_calls"] for r in done), default=0),
        "minutes": round((time.monotonic() - started) / 60, 1),
    }
    RESULTS.write_text(
        json.dumps(
            report | {"covered": covered, "not_covered": not_covered}, indent=2, ensure_ascii=False
        )
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
