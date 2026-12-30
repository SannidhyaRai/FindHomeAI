"""Simulates outages, used-up quotas and heavy use. Nothing here calls Gemini."""

import json
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from langchain_core.messages import AIMessage
from streamlit.testing.v1 import AppTest

from agents import gemini as gemini_module
from agents import runs
from agents.gemini import RESTING, AgentError, Gemini, Reason, reason_for
from config.settings import BACKUP_MODEL, CHAT_MODEL, MAX_AI_CALLS, MAX_QUESTIONS
from data.listing import PropertyType
from tests.fakes import FakeModel, call, homes_heading
from ui.components.chat import quota_reset_time
from utils.cache import AnswerCache, normalise

APP = str(Path(__file__).resolve().parent.parent / "app.py")

# Shortened from real Gemini errors, apart from DAILY, which copies PER_MINUTE's wording.
BUSY = "503 UNAVAILABLE. {'error': {'message': 'This model is currently experiencing high demand.'}}"
PER_MINUTE = "429 RESOURCE_EXHAUSTED. Generate content requests per minute limit exceeded on Free Tier."
DAILY = "429 RESOURCE_EXHAUSTED. Generate content requests per day limit exceeded on Free Tier."
BAD_KEY = "400 INVALID_ARGUMENT. API key not valid. Please pass a valid API key."


@pytest.fixture
def use(monkeypatch):
    """Give each model a script. A model with no script fails the test if it is called."""

    def start(main=(), backup=()):
        models = {CHAT_MODEL: FakeModel(*main), BACKUP_MODEL: FakeModel(*backup)}
        monkeypatch.setattr(gemini_module, "connect", lambda name: models[name])
        return models[CHAT_MODEL], models[BACKUP_MODEL]

    return start


def ask(gemini):
    return gemini.ask([], []).content


# The backup model


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (RuntimeError(BUSY), Reason.BUSY),
        (RuntimeError(PER_MINUTE), Reason.BUSY),
        (TimeoutError("The read operation timed out"), Reason.BUSY),
        (RuntimeError(DAILY), Reason.DAILY_LIMIT),
        (RuntimeError("quotaId: GenerateRequestsPerDayPerProject RESOURCE_EXHAUSTED"), Reason.DAILY_LIMIT),
        (RuntimeError(BAD_KEY), Reason.NOT_SET_UP),
        (RuntimeError("GOOGLE_API_KEY is not set"), Reason.NOT_SET_UP),
        (ValueError("a bug"), Reason.UNKNOWN),
    ],
)
def test_reasons_are_read_from_googles_errors(error, reason):
    assert reason_for(error) is reason


def test_backup_takes_over_for_the_rest_of_the_question(use):
    main, backup = use([RuntimeError(BUSY)], [AIMessage("one"), AIMessage("two")])
    gemini = Gemini()
    assert (ask(gemini), ask(gemini)) == ("one", "two")
    assert (gemini.calls, gemini.model, len(main.seen)) == (3, BACKUP_MODEL, 1)


def test_a_failed_model_is_skipped_for_a_while(use, monkeypatch):
    main, _ = use([RuntimeError(BUSY), AIMessage("back")], [AIMessage("a"), AIMessage("b")])
    assert (ask(Gemini()), ask(Gemini())) == ("a", "b")
    assert len(main.seen) == 1  # The second visitor did not wait for it

    now = gemini_module.time.monotonic()
    monkeypatch.setattr(gemini_module.time, "monotonic", lambda: now + 31)
    assert ask(Gemini()) == "back"


@pytest.mark.parametrize(
    ("main", "backup", "reason"),
    [
        (BUSY, BUSY, Reason.BUSY),
        (DAILY, DAILY, Reason.DAILY_LIMIT),
        (DAILY, BUSY, Reason.BUSY),  # The backup may recover in a minute
        (BAD_KEY, BAD_KEY, Reason.NOT_SET_UP),
    ],
)
def test_when_both_fail_the_error_says_why(use, main, backup, reason):
    use([RuntimeError(main)], [RuntimeError(backup)])
    with pytest.raises(AgentError) as error:
        ask(Gemini())
    assert error.value.reason is reason


def test_resting_models_are_not_called_at_all(use):
    use()
    for name in (CHAT_MODEL, BACKUP_MODEL):
        RESTING[name] = (float("inf"), Reason.DAILY_LIMIT)
    gemini = Gemini()
    with pytest.raises(AgentError) as error:
        ask(gemini)
    assert (gemini.calls, error.value.reason) == (0, Reason.DAILY_LIMIT)


def test_failed_calls_count_towards_the_cap(use):
    replies = [call("SearchHomes") for _ in range(MAX_AI_CALLS)]
    main, backup = use([RuntimeError(BUSY)], replies)
    gemini = Gemini()
    while gemini.can_call:
        gemini.ask([], [])
    assert gemini.calls == MAX_AI_CALLS == len(main.seen) + len(backup.seen)
    assert backup.choices[-1] == "none"  # The last call has to be an answer
    with pytest.raises(AgentError):
        gemini.ask([], [])


# Saved answers and logs


def test_cache_forgets_old_answers_and_stays_small():
    now = [0]
    cache = AnswerCache(seconds=10, size=2, clock=lambda: now[0])
    for key in "abc":
        cache.save((key,), key)
    assert [cache.get((key,)) for key in "abc"] == [None, "b", "c"]
    now[0] = 11
    assert cache.get(("c",)) is None


def test_small_typing_differences_are_the_same_question():
    assert normalise("  What is   RERA? ") == normalise("what is rera")
    assert normalise("under 1.3 crore") != normalise("under 13 crore")


def test_quota_reset_is_shown_in_india_time():
    utc = ZoneInfo("UTC")
    assert quota_reset_time(datetime(2026, 12, 25, 18, tzinfo=utc)) == "1:30 pm"
    assert quota_reset_time(datetime(2026, 7, 1, 18, tzinfo=utc)) == "12:30 pm"


@pytest.fixture
def logs():
    lines = []
    handler = logging.Handler()
    handler.emit = lambda record: lines.append(record.getMessage())
    runs.logger.addHandler(handler)
    yield lines
    runs.logger.removeHandler(handler)


# The app


def open_app():
    return AppTest.from_file(APP, default_timeout=60).run()


def send(app, text="2 BHK homes"):
    return app.chat_input(key="question_scout").set_value(text).run()


def last_reply(app):
    return app.chat_message[-1].markdown[0].value


def heading(app):
    return next(item.value for item in app.subheader if item.value.endswith("homes"))


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (BUSY, "try again in a minute"),
        (DAILY, "resets at"),
        (BAD_KEY, "isn't set up"),
        ("something strange", "Something went wrong"),
    ],
)
def test_filters_keep_working_whatever_fails(use, error, message):
    use([RuntimeError(error)], [RuntimeError(error)])
    app = send(open_app())
    assert not app.exception
    assert message in last_reply(app)
    app.multiselect(key="property_types").select("Plot").run()
    assert heading(app) == homes_heading(property_types={PropertyType.PLOT})


def test_app_works_without_a_key(monkeypatch):
    monkeypatch.setattr(gemini_module, "get_google_api_key", lambda: None)
    app = send(open_app())
    assert not app.exception and "isn't set up" in last_reply(app)


def test_a_bug_does_not_crash_the_app_or_leak_the_question(monkeypatch, logs):
    def broken(*args):
        raise ValueError("secret question")

    monkeypatch.setattr("agents.scout.ask_scout", broken)
    app = send(open_app(), "secret question")
    assert not app.exception and "Something went wrong" in last_reply(app)
    assert "ValueError in broken" in logs[0] and "secret" not in logs[0]


def test_repeated_question_uses_the_saved_answer(use, logs):
    main, _ = use([call("SearchHomes", bhk=[2]), AIMessage("Nine homes.")])
    send(open_app())
    second = send(open_app(), "2 bhk HOMES?")
    assert len(main.seen) == 2  # All from the first visitor
    assert last_reply(second) == "Nine homes."
    assert heading(second) == homes_heading(bhk={2})
    assert "questions_asked" not in second.session_state

    first, repeat = map(json.loads, logs)
    assert first["steps"] == ["SearchHomes", "answer"] and first["ai_calls"] == 2
    assert repeat["outcome"] == "cached"
    assert "bhk" not in "".join(logs).lower()


def test_failed_answers_are_not_saved(use):
    use([call("SearchHomes", bhk=[2]), RuntimeError(BUSY)], [RuntimeError(BUSY)])
    app = send(open_app())
    found = homes_heading(bhk={2}).split()[0]
    assert last_reply(app).startswith(f"I found {found} homes")
    RESTING.clear()
    use([call("SearchHomes", bhk=[2]), AIMessage("A proper answer.")])
    assert last_reply(send(open_app())) == "A proper answer."


def test_visit_limit_stops_questions_but_not_filters(use):
    use([AIMessage(f"Reply {n}") for n in range(MAX_QUESTIONS)])
    app = open_app()
    for n in range(MAX_QUESTIONS):
        assert not app.chat_input(key="question_scout").disabled
        send(app, f"question {n}")
    assert app.chat_input(key="question_scout").disabled
    assert any("limit for one visit" in item.value for item in app.info)
    app.radio(key="agent").set_value("Guide").run()
    assert app.chat_input(key="question_guide").disabled  # Both agents share the limit
    app.multiselect(key="property_types").select("Plot").run()
    assert heading(app) == homes_heading(property_types={PropertyType.PLOT})
