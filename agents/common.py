"""Small things that every agent shares."""

from collections.abc import Sequence
from typing import NamedTuple

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage

_HISTORY_LENGTH = 6  # Earlier messages sent along with a question


class ChatTurn(NamedTuple):
    role: str  # "user" or "assistant"
    text: str


def recent_messages(history: Sequence[ChatTurn]) -> list[AnyMessage]:
    return [
        HumanMessage(turn.text) if turn.role == "user" else AIMessage(turn.text)
        for turn in history[-_HISTORY_LENGTH:]
    ]
