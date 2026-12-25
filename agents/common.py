"""What every agent shares."""

from collections.abc import Sequence
from typing import NamedTuple

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from config.settings import CHAT_MODEL, get_google_api_key

_HISTORY_LENGTH = 6  # Earlier messages sent along with a question


class AgentError(Exception):
    """An agent could not answer, for example because Gemini is busy or the quota ran out."""


class ChatTurn(NamedTuple):
    role: str  # "user" or "assistant"
    text: str


def make_model(name: str = CHAT_MODEL) -> ChatGoogleGenerativeAI:
    api_key = get_google_api_key()
    if api_key is None:
        raise AgentError("GOOGLE_API_KEY is not set")
    # max_retries=1 means a single attempt, so no hidden calls use up the quota.
    return ChatGoogleGenerativeAI(model=name, api_key=api_key, max_retries=1, timeout=30)


def recent_messages(history: Sequence[ChatTurn]) -> list[AnyMessage]:
    return [
        HumanMessage(turn.text) if turn.role == "user" else AIMessage(turn.text)
        for turn in history[-_HISTORY_LENGTH:]
    ]
