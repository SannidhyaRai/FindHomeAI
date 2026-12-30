"""A scripted stand-in for the AI, so tests never call Gemini."""

from types import SimpleNamespace

from langchain_core.messages import AIMessage

from agents.gemini import Gemini
from config.settings import DEFAULT_CITY
from data.loader import load_sample_listings
from utils.filters import ListingFilters, filter_listings


def homes_heading(**filters) -> str:
    """The heading the app should show with these filters."""
    homes = load_sample_listings(DEFAULT_CITY)
    return f"{len(filter_listings(homes, ListingFilters(**filters)))} of {len(homes)} homes"


class FakeModel:
    """Replays a script. Each entry is a reply, or an error to raise."""

    def __init__(self, *script):
        self.script = list(script)
        self.seen = []
        self.choices = []

    def bind_tools(self, tools, tool_choice=None):
        def invoke(messages):
            self.seen.append(messages)
            self.choices.append(tool_choice)
            step = self.script.pop(0)
            if isinstance(step, Exception):
                raise step
            return step

        return SimpleNamespace(invoke=invoke)


def call(tool, **args):
    return AIMessage("", tool_calls=[{"name": tool, "args": args, "id": f"{tool}-{len(args)}"}])


def gemini(model: FakeModel) -> Gemini:
    """One scripted model with no backup, and nothing remembered between tests."""
    return Gemini(models=["fake"], connect_to=lambda name: model, resting={})
