"""Gives the eval scripts one model at a time, within the free limit per minute."""

import sys
from functools import cache
from pathlib import Path

from langchain_core.rate_limiters import InMemoryRateLimiter

from agents.gemini import Gemini, connect
from config.settings import BACKUP_MODEL, CHAT_MODEL


def agent_model() -> str:
    return BACKUP_MODEL if "--backup" in sys.argv else CHAT_MODEL


def results_file(agent: str) -> Path:
    suffix = "_backup" if agent_model() == BACKUP_MODEL else ""
    return Path(__file__).with_name(f"{agent}_results{suffix}.json")


@cache
def limited(name: str):
    model = connect(name)
    model.timeout = 60  # A slow answer still counts here
    model.rate_limiter = InMemoryRateLimiter(requests_per_second=0.22, max_bucket_size=1)
    return model


def new_gemini() -> Gemini:
    """No backup, so the scores always belong to one model."""
    return Gemini(models=[agent_model()], connect_to=limited, resting={})
