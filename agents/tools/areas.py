"""The Area Analyst's tools: look up one area, compare several, and look around a home.

Scores come from utils/area_scores.py. The AI chooses what to look up and explains
it, but every score, rank and average is worked out here in code.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from difflib import get_close_matches
from functools import cached_property
from typing import Literal

from pydantic import BaseModel, Field

from agents.tools.homes import ToolError
from data.listing import Listing
from data.places import ROAD_RADIUS_KM, CityPlaces, PlaceType
from utils.area_scores import AreaScore, get_overall, score_area
from utils.geo import distance_km

_PLACES_PER_TYPE = 3
_KINDS = {
    "schools": PlaceType.SCHOOL,
    "hospitals": PlaceType.HOSPITAL,
    "open metro stations": PlaceType.METRO,
    "metro stations being built, not open yet": PlaceType.METRO_UNDER_CONSTRUCTION,
    "ring roads and highways": PlaceType.MAIN_ROAD,
    "bus stops": PlaceType.BUS_STOP,
    "supermarkets": PlaceType.SUPERMARKET,
    "malls": PlaceType.MALL,
    "parks": PlaceType.PARK,
}

Category = Literal["Schools", "Healthcare", "Connectivity", "Shopping", "Green spaces"]


class ScoreArea(BaseModel):
    """Look up one area: its scores out of 10, the reasons for them, and the nearest places by name."""

    area: str = Field(min_length=1, description="One area, spelled as in the list of areas.")


class CompareAreas(BaseModel):
    """Rank areas from best to worst. Use it for 'which area is best' and to compare areas."""

    areas: list[str] = Field(
        default=[], description="The areas to compare. Leave empty to compare all of them."
    )
    categories: list[Category] = Field(
        default=[],
        description="Only the categories the user cares about. Connectivity covers metro, main "
        "roads and buses. Leave empty to rank by the overall score.",
    )


class LookAroundHome(BaseModel):
    """Find one home from this app by its name, and get the places nearest to it with distances."""

    name: str = Field(min_length=1, description="The home's name, as the user wrote it.")


class NotFound(ToolError):
    """The user named something we don't have, or a name that fits several homes."""

    def __init__(self, name: str, options: Sequence[str], message: str) -> None:
        super().__init__(message)
        self.name = name
        self.options = tuple(options)  # Homes it could be


class AreaBook:
    """Every area's score, worked out once, and the homes in them."""

    def __init__(self, city: CityPlaces, homes: Sequence[Listing] = ()) -> None:
        self.city = city
        self.homes = {home.title: home for home in homes}

    @cached_property
    def scores(self) -> dict[str, AreaScore]:
        return {area: score_area(area, self.city) for area in self.city.areas}

    def find(self, name: str) -> str:
        """The area's proper name. Raises NotFound if we don't have it."""
        known = {letters(area): area for area in self.city.areas}
        if letters(name) not in known:
            raise NotFound(
                name,
                (),
                f"There is no area called {name}. Areas with data: {', '.join(self.city.areas)}. "
                "Never use another area in its place. If it could be a home, call LookAroundHome.",
            )
        return known[letters(name)]

    def find_home(self, name: str) -> Listing:
        """The home with this name. Small spelling mistakes are fine, but never guess."""
        known = {letters(title): home for title, home in self.homes.items()}
        if letters(name) in known:
            return known[letters(name)]
        words = re.findall(r"\w+", name.casefold())
        options = []
        for title in self.homes:
            whole = re.findall(r"\w+", title.casefold())
            # One word is only enough if it starts the name, or "airport" would find a home.
            if set(words) <= set(whole) and (len(words) > 1 or words[0] == whole[0]):
                options.append(title)
        if not options:
            close = get_close_matches(letters(name), known, n=3, cutoff=0.85)
            options = [known[match].title for match in close]
        if len(options) == 1:
            return self.homes[options[0]]
        if options:
            message = f"Several homes fit {name}: {', '.join(options)}. Don't choose one yourself."
        else:
            message = f"There is no home called {name}. Never use another home in its place."
        raise NotFound(name, options, message)


@dataclass(frozen=True)
class Findings:
    """What a tool found. facts holds what the AI was told about each area or home."""

    facts: dict[str, dict]


def run_area_tool(name: str, args: dict, book: AreaBook) -> Findings:
    if name == ScoreArea.__name__:
        return _score(ScoreArea(**args), book)
    if name == CompareAreas.__name__:
        return _compare(CompareAreas(**args), book)
    if name == LookAroundHome.__name__:
        return _look_around(LookAroundHome(**args), book)
    raise ToolError(f"There is no tool called {name}.")


def _look_around(args: LookAroundHome, book: AreaBook) -> Findings:
    home = book.find_home(args.name)
    overall = {name: score.overall for name, score in book.scores.items()}
    facts = {
        "home": home.title,
        "area": home.locality,
        # The home is invented, so it gets no score of its own.
        "overall_score_of_the_area_out_of_10": _shown(overall[home.locality]),
        "rank_of_the_area": _rank(overall)[home.locality],
        "nearest_places": _nearest_places((home.latitude, home.longitude), book.city),
    }
    return Findings({home.title: facts})


def _score(args: ScoreArea, book: AreaBook) -> Findings:
    area = book.find(args.area)
    result = book.scores[area]
    facts = {
        "area": area,
        "overall_score_out_of_10": _shown(result.overall),
        **_rank({name: score.overall for name, score in book.scores.items()})[area],
        "categories": {
            category.name: {"score": _shown(category.score), "reasons": category.reasons}
            for category in result.categories
        },
        "nearest_places": _nearest_places(book.city.areas[area], book.city),
    }
    return Findings({area: facts})


def _compare(args: CompareAreas, book: AreaBook) -> Findings:
    areas = list(dict.fromkeys(book.find(name) for name in args.areas)) or list(book.city.areas)
    if len(areas) == 1:
        raise ToolError("Give at least two areas, or none to compare all of them.")
    totals, shown = {}, {}
    for area in areas:
        result = book.scores[area]
        wanted = args.categories or [category.name for category in result.categories]
        chosen = tuple(category for category in result.categories if category.name in wanted)
        totals[area] = get_overall(chosen) if args.categories else result.overall
        shown[area] = {c.name: _shown(c.score) for c in chosen}
    label = "score_for_chosen_categories" if args.categories else "overall_score_out_of_10"
    ranks = _rank(totals)
    return Findings(
        {
            area: {"area": area, label: _shown(totals[area]), **rank, "categories": shown[area]}
            for area, rank in ranks.items()
        }
    )


def _rank(totals: dict[str, float | None]) -> dict[str, dict]:
    """Best first. Areas with the same score share a rank."""
    order = sorted(totals, key=lambda area: -(totals[area] or 0))
    values = [totals[area] for area in order]
    return {
        area: {"rank": values.index(totals[area]) + 1, "areas_ranked": len(order)} for area in order
    }


def _nearest_places(point: tuple[float, float], city: CityPlaces) -> dict[str, list[str]]:
    limits = {PlaceType.METRO: float("inf"), PlaceType.MAIN_ROAD: ROAD_RADIUS_KM}
    nearby = {}
    for label, kind in _KINDS.items():
        limit = limits.get(kind, city.radius_km)
        found: dict[str, float] = {}
        for place in city.places:
            distance = distance_km(point, place.position)
            if place.type is kind and distance <= limit:
                # Small parks and bus stops often have no name on the map.
                name = place.name or f"an unnamed {label.removesuffix('s')}"
                found[name] = min(distance, found.get(name, distance))
        closest = sorted(found.items(), key=lambda item: item[1])[:_PLACES_PER_TYPE]
        nearby[label] = [f"{name}, {_distance(km)}" for name, km in closest] or [
            f"None within {limit:g} km"
        ]
    return nearby


def _distance(km: float) -> str:
    return "less than 0.1 km" if km < 0.05 else f"{km:.1f} km"


def _shown(score: float | None) -> float | str:
    return "Not available" if score is None else score


def letters(name: str) -> str:
    """Only the letters and digits, so spacing and punctuation don't matter."""
    return re.sub(r"[\W_]+", "", name.casefold())


def mentioned_areas(text: str, areas: Iterable[str]) -> list[str]:
    """Areas named in a text. People shorten names, so "hsr" is enough to mean HSR Layout."""
    return [
        area
        for area in areas
        if re.search(rf"\b{re.escape(area.split()[0])}\b", text, re.IGNORECASE)
    ]
