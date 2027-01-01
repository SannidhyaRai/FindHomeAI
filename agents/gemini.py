"""Every AI call goes through here: the call cap, the backup model and error reasons."""

import re
import time
from collections.abc import Callable, Sequence
from enum import StrEnum
from typing import Any

from langchain_core.messages import AIMessage, AnyMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from config.settings import BACKUP_MODEL, CHAT_MODEL, MAX_AI_CALLS, get_google_api_key


class Reason(StrEnum):
    """Why an agent could not answer. The app uses this to tell visitors what to do."""

    NOT_SET_UP = "not_set_up"  # The API key is missing or wrong
    BUSY = "busy"  # Overloaded, too slow, or over the limit per minute
    DAILY_LIMIT = "daily_limit"
    NO_DATA = "no_data"  # The saved data an agent needs could not be read
    UNKNOWN = "unknown"


# Move on from the main model quickly, but give the backup longer, as nothing comes after it.
_TIMEOUT_SECONDS = {CHAT_MODEL: 20, BACKUP_MODEL: 40}

# After failing, a model is skipped for this many seconds, so visitors don't wait for it.
_REST_SECONDS = {Reason.BUSY: 30, Reason.DAILY_LIMIT: 3600}

# Models being skipped: when to try each one again, and why. Shared by all visitors.
RESTING: dict[str, tuple[float, Reason]] = {}


class AgentError(Exception):
    """An agent could not answer."""

    def __init__(self, message: str, reason: Reason = Reason.UNKNOWN) -> None:
        super().__init__(message)
        self.reason = reason


def reason_for(error: BaseException) -> Reason:
    """Work out the reason from Google's error message."""
    text = f"{type(error).__name__} {error}"
    if re.search(r"API[_ ]KEY|UNAUTHENTICATED|PERMISSION_DENIED", text, re.IGNORECASE):
        return Reason.NOT_SET_UP
    if "RESOURCE_EXHAUSTED" in text and re.search(r"per ?day", text, re.IGNORECASE):
        return Reason.DAILY_LIMIT
    if re.search(
        r"RESOURCE_EXHAUSTED|UNAVAILABLE|DEADLINE_EXCEEDED|INTERNAL\b|time(d )?out|connect",
        text,
        re.IGNORECASE,
    ):
        return Reason.BUSY
    return Reason.UNKNOWN


def connect(name: str) -> ChatGoogleGenerativeAI:
    api_key = get_google_api_key()
    if api_key is None:
        raise AgentError("GOOGLE_API_KEY is not set", Reason.NOT_SET_UP)
    # max_retries=1 means a single attempt, so no hidden calls use up the quota.
    return ChatGoogleGenerativeAI(
        model=name, api_key=api_key, max_retries=1, timeout=_TIMEOUT_SECONDS[name]
    )


class Gemini:
    """The AI for one question. Create a new one each time, because it counts the calls."""

    def __init__(
        self,
        models: Sequence[str] = (CHAT_MODEL, BACKUP_MODEL),
        connect_to: Callable[[str], Any] | None = None,
        resting: dict[str, tuple[float, Reason]] | None = None,
    ) -> None:
        self._models = list(models)
        self._connect = connect_to or connect
        self._resting = RESTING if resting is None else resting
        self.calls = 0  # Failed calls count too
        self.model: str | None = None  # The one that answered last
        self.steps: list[str] = []
        self.errors: list[str] = []

    @property
    def can_call(self) -> bool:
        return self.calls < MAX_AI_CALLS

    def ask(
        self, messages: Sequence[AnyMessage], tools: list, tool_choice: str | None = None
    ) -> AIMessage:
        """Get the next reply, moving to the backup model if the main one fails."""
        reasons, last_error = [], None
        for name in list(self._models):
            rest_until, reason = self._resting.get(name, (0, None))
            if time.monotonic() < rest_until:
                reasons.append(reason)
                continue
            if not self.can_call:
                break
            self.calls += 1
            # On the last call the AI has to answer, because no tool could run after it.
            choice = tool_choice if self.can_call else "none"
            try:
                reply = self._connect(name).bind_tools(tools, tool_choice=choice).invoke(messages)
            except Exception as error:
                last_error = error
                reason = error.reason if isinstance(error, AgentError) else reason_for(error)
                reasons.append(reason)
                self.errors.append(f"{name}: {reason} ({type(error).__name__})")
                self._models.remove(name)  # Not used again for this question
                if reason in _REST_SECONDS:
                    self._resting[name] = (time.monotonic() + _REST_SECONDS[reason], reason)
                continue
            self.model = name
            self.steps += [call["name"] for call in reply.tool_calls] or ["answer"]
            return reply

        # If any model is only busy, trying again soon can work.
        reason = next((reason for reason in Reason if reason in reasons), Reason.UNKNOWN)
        raise AgentError("No Gemini model could answer", reason) from last_error
