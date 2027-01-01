"""Scores an area out of 10 from the places around it. No AI is involved.

Distances are straight lines from the area's centre, so real trips are longer.
"""

from dataclasses import dataclass
from math import inf, sqrt

from data.places import ROAD_RADIUS_KM, CityPlaces, Place, PlaceType
from utils.geo import distance_km

# How much each category counts. Categories without data are left out of the
# overall score, and the rest are scaled up to fill the gap.
WEIGHTS = {
    "Schools": 15,
    "Healthcare": 15,
    "Connectivity": 20,
    "Shopping": 10,
    "Green spaces": 10,
    "Safety": 15,
    "Growth": 15,
}
NO_SOURCE = "No reliable figures were found for each area"

# Every place of each type with its distance from the area, nearest first.
Found = dict[PlaceType, list[tuple[float, Place]]]


@dataclass(frozen=True)
class CategoryScore:
    name: str
    score: float | None  # Out of 10. None means "Not available"
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class AreaScore:
    area: str
    overall: float | None
    categories: tuple[CategoryScore, ...]


def score_amount(amount: float, plenty: float) -> float:
    """0 to 1. Reaches 1 at `plenty`, and each extra one adds less than the last."""
    return min(1.0, sqrt(max(0.0, amount) / plenty))


def score_distance(km: float | None, near: float, far: float) -> float:
    """0 to 1. Full marks up to `near`, falling steadily to 0 at `far` or if none was found."""
    if km is None:
        return 0.0
    return min(1.0, max(0.0, (far - km) / (far - near)))


def score_area(area: str, city: CityPlaces) -> AreaScore:
    """Score one area. Raises KeyError if the area is not in the city's data."""
    center = city.areas[area]
    found: Found = {kind: [] for kind in PlaceType}
    for place in city.places:
        found[place.type].append((distance_km(center, place.position), place))
    for nearby in found.values():
        nearby.sort(key=lambda item: item[0])

    categories = (
        _schools(found),
        _healthcare(found, city.radius_km),
        _connectivity(found),
        _shopping(found, city.radius_km),
        _green_spaces(found),
        CategoryScore("Safety", None, (NO_SOURCE,)),
        CategoryScore("Growth", None, (NO_SOURCE,)),
    )
    return AreaScore(area, get_overall(categories), categories)


def get_overall(categories: tuple[CategoryScore, ...]) -> float | None:
    """Weighted average of the categories that have a score."""
    scored = [(c.score, WEIGHTS[c.name]) for c in categories if c.score is not None]
    if not scored:
        return None
    return round(sum(score * weight for score, weight in scored) / sum(w for _, w in scored), 1)


def _within(found: Found, kind: PlaceType, km: float) -> list[Place]:
    return [place for distance, place in found[kind] if distance <= km]


def _nearest(found: Found, kind: PlaceType, limit_km: float) -> tuple[float | None, str]:
    """Distance to the nearest one and its name, or None if it is beyond the limit."""
    if not found[kind] or found[kind][0][0] > limit_km:
        return None, ""
    distance, place = found[kind][0]
    return distance, place.name or "unnamed"


def _count(amount: int, one: str, many: str) -> str:
    return f"{amount or 'No'} {one if amount == 1 else many}"


def _missing(name: str, found: Found, *kinds: PlaceType) -> CategoryScore | None:
    """If a whole city has none of something, the data is missing, not the places."""
    if all(found[kind] for kind in kinds):
        return None
    return CategoryScore(name, None, ("The map data for this is missing",))


def _schools(found: Found) -> CategoryScore:
    if missing := _missing("Schools", found, PlaceType.SCHOOL):
        return missing
    schools = len(_within(found, PlaceType.SCHOOL, 2))
    score = 10 * score_amount(schools, plenty=60)
    reason = f"{_count(schools, 'school', 'schools')} within 2 km"
    return CategoryScore("Schools", round(score, 1), (reason,))


def _healthcare(found: Found, radius_km: float) -> CategoryScore:
    if missing := _missing("Healthcare", found, PlaceType.HOSPITAL):
        return missing
    hospitals = len(_within(found, PlaceType.HOSPITAL, 3))
    distance, name = _nearest(found, PlaceType.HOSPITAL, radius_km)
    nearest = f"Nearest is {name}, {distance:.1f} km away" if name else "None found nearby"
    score = 5 * score_amount(hospitals, plenty=60) + 5 * score_distance(distance, 0.5, radius_km)
    return CategoryScore(
        "Healthcare",
        round(score, 1),
        (f"{_count(hospitals, 'hospital', 'hospitals')} within 3 km", nearest),
    )


def _connectivity(found: Found) -> CategoryScore:
    """How easy it is to reach the rest of the city. Traffic isn't included."""
    needed = (PlaceType.METRO, PlaceType.MAIN_ROAD, PlaceType.BUS_STOP)
    if missing := _missing("Connectivity", found, *needed):
        return missing
    stops = len(_within(found, PlaceType.BUS_STOP, 1))
    distance, name = _nearest(found, PlaceType.METRO, inf)
    road_distance, road = _nearest(found, PlaceType.MAIN_ROAD, ROAD_RADIUS_KM)
    score = (
        6 * score_distance(distance, 0.5, 5)
        + 2 * score_distance(road_distance, 0.5, 4)
        + 2 * score_amount(stops, plenty=20)
    )
    reasons = [
        f"Nearest open metro station is {name}, {distance:.1f} km away",
        f"Nearest ring road or highway is {road}, {road_distance:.1f} km away"
        if road
        else f"No ring road or highway within {ROAD_RADIUS_KM} km",
        f"{_count(stops, 'bus stop', 'bus stops')} within 1 km",
    ]
    coming, coming_name = _nearest(found, PlaceType.METRO_UNDER_CONSTRUCTION, 3)
    # A second line at an open station isn't a new station.
    if coming is not None and coming < distance and coming_name != name:
        reasons.append(
            f"{coming_name} metro station is being built {coming:.1f} km away (not in the score)"
        )
    return CategoryScore("Connectivity", round(score, 1), tuple(reasons))


def _shopping(found: Found, radius_km: float) -> CategoryScore:
    if missing := _missing("Shopping", found, PlaceType.SUPERMARKET, PlaceType.MALL):
        return missing
    shops = len(_within(found, PlaceType.SUPERMARKET, 1))
    # Places further out were not collected, so the nearest one could be missed.
    distance, name = _nearest(found, PlaceType.MALL, radius_km)
    mall = f"Nearest mall is {name}, {distance:.1f} km away" if name else "No mall found nearby"
    score = 6 * score_amount(shops, plenty=10) + 4 * score_distance(distance, 1, radius_km)
    shops_text = f"{_count(shops, 'supermarket', 'supermarkets')} within 1 km"
    return CategoryScore("Shopping", round(score, 1), (shops_text, mall))


def _green_spaces(found: Found) -> CategoryScore:
    if missing := _missing("Green spaces", found, PlaceType.PARK):
        return missing
    parks = len(_within(found, PlaceType.PARK, 1))
    hectares = sum(park.size_sqm or 0 for park in _within(found, PlaceType.PARK, 2)) / 10_000
    score = 5 * score_amount(parks, plenty=15) + 5 * score_amount(hectares, plenty=50)
    return CategoryScore(
        "Green spaces",
        round(score, 1),
        (
            f"{_count(parks, 'public park', 'public parks')} within 1 km",
            f"{hectares:.0f} hectares of parkland within 2 km",
        ),
    )
