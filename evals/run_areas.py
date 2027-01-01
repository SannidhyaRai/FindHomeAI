"""Measure whether the Area Analyst looks up the right places and sticks to what it finds.

This calls Gemini about 100 times, plus 43 on a second model that judges the answers,
so run it by hand: python -m evals.run_areas
It takes about nine minutes, because the free tier allows 15 calls a minute.
Add --backup to measure the backup model instead.

If Gemini was too busy for some questions, add --retry-failed to run only those again.
Don't use it after changing the agent, because it keeps the earlier answers.
"""

import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agents.area_analyst import AreaAnswer, ask_area_analyst
from agents.common import ChatTurn
from agents.gemini import AgentError
from agents.tools.areas import AreaBook, run_area_tool
from config.settings import CITIES, DEFAULT_CITY
from data.loader import load_sample_listings
from data.places import load_city_places
from evals.judge import JUDGE_MODEL, find_unsupported, get_judge
from evals.models import agent_model, new_gemini, results_file

CASES = Path(__file__).with_name("area_cases.json")
RESULTS = results_file("area")
_JUDGE_NOTES = """
The sources are distances, and scores out of 10, where higher is better. Calling a high score strong or a low score weak is supported, and so is saying which score is higher or that close scores are about equal. Naming what a kind of user cares about is supported. Claims about quality, safety, traffic, travel times or atmosphere are not. A station that is being built is not open.
"""


def main() -> None:
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    book = AreaBook(load_city_places(DEFAULT_CITY), load_sample_listings(DEFAULT_CITY))
    city = CITIES[DEFAULT_CITY]["name"]
    judge = get_judge()

    earlier = {}
    if "--retry-failed" in sys.argv:
        saved = json.loads(RESULTS.read_text(encoding="utf-8"))
        earlier = {
            row["question"]: row
            for row in saved["answerable"] + saved["not_answerable"]
            if "error" not in row and "judge_error" not in row
        }

    def ask(case: dict) -> AreaAnswer:
        history = []
        if "after" in case:
            first = ask_area_analyst(case["after"], book, city, gemini=new_gemini())
            history = [ChatTurn("user", case["after"]), ChatTurn("assistant", first.text)]
        gemini = new_gemini()
        answer = ask_area_analyst(case["question"], book, city, history, gemini)
        if gemini.errors:
            # The app would show a summary here, but that says nothing about the AI.
            raise AgentError(f"Gemini failed on the way: {gemini.errors}")
        return answer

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
            "written_by_ai": answer.complete,
            "ai_calls": answer.ai_calls,
            "tools": list(answer.tools_used),
            "answer": answer.text,
        }
        row["missing_reply"] = [
            part for part in case.get("reply", []) if part.casefold() not in answer.text.casefold()
        ]
        if "facts" not in case or answer.declined:
            return row
        row["right_places"] = set(case["areas"]) <= set(answer.facts)
        row["missing_facts"] = [
            fact for fact in case["facts"] if not re.search(fact, answer.text, re.IGNORECASE)
        ]
        try:
            sources = json.dumps(answer.facts, ensure_ascii=False)
            row["unsupported_claims"] = find_unsupported(
                judge, case["question"], sources, answer.text, _JUDGE_NOTES
            )
        except Exception as error:
            row["judge_error"] = f"{error!r:.200}"
        return row

    def judge_catches(case: dict) -> bool:
        facts = run_area_tool("ScoreArea", {"area": case["area"]}, book).facts
        sources = json.dumps(facts, ensure_ascii=False)
        return bool(find_unsupported(judge, case["question"], sources, case["answer"], _JUDGE_NOTES))

    started = time.monotonic()
    first = run(cases["answerable"][0])
    if "error" in first or "judge_error" in first:
        raise SystemExit(f"Stopped, because the first question failed. {first}")
    with ThreadPoolExecutor(max_workers=6) as pool:
        answerable = [first, *pool.map(run, cases["answerable"][1:])]
        not_answerable = list(pool.map(run, cases["not_answerable"]))
        caught = list(pool.map(judge_catches, cases["wrong_answers"]))

    rows = answerable + not_answerable
    done = [row for row in rows if "error" not in row]
    asked = [row for row in answerable if "error" not in row]
    judged = [row for row in asked if "unsupported_claims" in row]
    with_reply = {case["question"] for case in cases["not_answerable"] if "reply" in case}
    named = [r for r in not_answerable if r["question"] in with_reply and "error" not in r]

    if len(done) < 0.75 * len(rows):
        failed = next(row["error"] for row in rows if "error" in row)
        raise SystemExit(f"Nothing saved, because only {len(done)} of {len(rows)} ran. {failed}")

    def share(rows_that_pass: list, out_of: list) -> float:
        return round(len(rows_that_pass) / max(len(out_of), 1), 3)

    report = {
        "model": agent_model(),
        "judge": JUDGE_MODEL,
        "answerable_questions": len(answerable),
        "unanswerable_questions": len(not_answerable),
        "could_not_run": len(rows) - len(done),
        "could_not_judge": len([row for row in asked if "judge_error" in row]),
        "looks_up_the_right_places": share([r for r in asked if r.get("right_places")], asked),
        "looks_up_the_right_places_target": 0.9,
        "answers_with_the_expected_facts": share(
            [r for r in asked if r.get("missing_facts") == []], asked
        ),
        "supported_by_the_data": share([r for r in judged if not r["unsupported_claims"]], judged),
        "supported_by_the_data_target": 0.9,
        "judge_catches_wrong_answers": f"{sum(caught)} of {len(caught)}",
        "declines_unanswerable_questions": share(
            [r for r in not_answerable if r.get("declined")],
            [r for r in not_answerable if "error" not in r],
        ),
        "declines_unanswerable_questions_target": 1.0,
        "explains_unknown_or_unclear_names": f"{sum(not r['missing_reply'] for r in named)} "
        f"of {len(named)}",
        "replaced_by_a_summary": len([r for r in asked if not r["written_by_ai"]]),
        "average_ai_calls": round(sum(r["ai_calls"] for r in done) / max(len(done), 1), 2),
        "most_ai_calls": max((r["ai_calls"] for r in done), default=0),
        "minutes": round((time.monotonic() - started) / 60, 1),
    }
    details = {"answerable": answerable, "not_answerable": not_answerable}
    RESULTS.write_text(
        json.dumps(report | details, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
