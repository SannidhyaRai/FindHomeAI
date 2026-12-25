"""Remembers answers for a while, so a repeated question costs nothing."""

import re
import time
from collections import OrderedDict
from collections.abc import Callable
from threading import Lock
from typing import Any


class AnswerCache:
    """Keeps the most recent answers in memory. Safe for several visitors at once."""

    def __init__(
        self, seconds: float, size: int, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._seconds, self._size, self._clock = seconds, size, clock
        self._answers: OrderedDict[tuple, tuple[float, Any]] = OrderedDict()
        self._lock = Lock()

    def get(self, key: tuple) -> Any | None:
        with self._lock:
            saved_at, answer = self._answers.get(key, (None, None))
            if saved_at is None or self._clock() - saved_at > self._seconds:
                return None
            return answer

    def save(self, key: tuple, answer: Any) -> None:
        with self._lock:
            self._answers[key] = (self._clock(), answer)
            self._answers.move_to_end(key)
            if len(self._answers) > self._size:
                self._answers.popitem(last=False)


def normalise(question: str) -> str:
    """Make small differences in typing count as the same question."""
    return re.sub(r"\s+", " ", question).strip(" ?!.").casefold()
