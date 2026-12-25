"""Runs an agent for one question: checks the cache first, and logs what happened.

Logs never contain what the visitor typed, the answer or the API key.
"""

import json
import logging
import sys
import time
import traceback
from collections.abc import Callable
from typing import Any, NamedTuple

from agents.gemini import AgentError, Gemini, Reason
from utils.cache import AnswerCache

logger = logging.getLogger("findhome.runs")
if not logger.handlers:
    # Streamlit Cloud shows this in the app's logs.
    logger.addHandler(logging.StreamHandler(sys.stderr))
    logger.setLevel(logging.INFO)
    logger.propagate = False


class Run(NamedTuple):
    answer: Any
    cached: bool


def run_agent(agent: str, key: tuple, cache: AnswerCache, ask: Callable[[Gemini], Any]) -> Run:
    """Raises AgentError if the agent can't answer, whatever went wrong."""
    started = time.monotonic()
    saved = cache.get((agent, *key))
    if saved is not None:
        _log(agent, "cached", started)
        return Run(saved, cached=True)

    gemini = Gemini()
    try:
        answer = ask(gemini)
    except AgentError as error:
        _log(agent, "failed", started, gemini, reason=error.reason)
        raise
    except Exception as error:
        # An error message could repeat what the visitor typed, so log only where it happened.
        frame = traceback.extract_tb(error.__traceback__)[-1]
        place = f"{type(error).__name__} in {frame.name}, line {frame.lineno}"
        _log(agent, "crashed", started, gemini, place=place)
        raise AgentError("Unexpected error", Reason.UNKNOWN) from error

    if answer.complete:
        cache.save((agent, *key), answer)
    _log(agent, "answered" if answer.complete else "partly answered", started, gemini)
    return Run(answer, cached=False)


def _log(
    agent: str, outcome: str, started: float, gemini: Gemini | None = None, **details: str
) -> None:
    entry = {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "agent": agent,
        "outcome": outcome,
        "seconds": round(time.monotonic() - started, 1),
    }
    if gemini is not None:
        entry |= {
            "ai_calls": gemini.calls,
            "model": gemini.model,
            "steps": gemini.steps,
            "errors": gemini.errors,
        }
    logger.info(json.dumps(entry | details))
