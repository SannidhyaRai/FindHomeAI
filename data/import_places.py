"""Download nearby places from OpenStreetMap, clean them and save them.

Run now and then to refresh the saved places: python -m data.import_places
The app only reads the saved file, so it never waits for OpenStreetMap.
"""

import json
import re
import urllib.parse
import urllib.request
from math import cos, radians

from config.settings import DEFAULT_CITY, PLACES_DIR, SAMPLE_DATA_DIR
from data.places import ROAD_RADIUS_KM, CityPlaces, Place, PlaceType
from utils.geo import closest_point, distance_km

SERVERS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)
RADIUS_KM = 3
CITY_BOX = "12.75,77.4,13.25,77.9"  # Metro stations are collected for the whole city
METRES_PER_DEGREE = 111_195

MIN_PARK_SQM = 1_000  # Smaller ones are mostly traffic islands and corners
MIN_MALL_SQM = 2_000  # Smaller ones are single shops

# OpenStreetMap is edited by volunteers, so some places are tagged wrongly.
HOSPITAL = re.compile(
    r"hospital|nursing home|cloud ?nine|motherhood|apollo cradle|sakra|cytecare|\bhcg\b", re.I
)
NOT_GENERAL_HOSPITAL = re.compile(
    r"dent|\beye|net(h)?ra|vision|skin|hair|ayur|unani|siddha|homeo|physio|clinic|pharma"
    r"|diagnos|fertil|\bivf\b|\bopd\b|\bblock\b|department|veterinary|\bpets?\b|animal",
    re.I,
)
NOT_SCHOOL = re.compile(
    r"coaching|tuition|training|software|computer|driving|music|dance|\barts?\b|sports|yoga"
    r"|play ?school|pre-? ?school|nursery school|kidzee|eurokids|creche|day ?care"
    r"|learning cent|montessori(?!.*school)|^(?!.*school).*college",
    re.I,
)
NOT_PARK = re.compile(r"school|college|apartment|common area|court\b|club", re.I)
CLOSED_SHOP = re.compile(r"big bazaar|hyper ?city", re.I)  # Chains that no longer exist
# Flyovers and underpasses often can't be joined where they pass, so use the road itself.
NOT_MAIN_ROAD = re.compile(r"flyover|underpass|service road", re.I)
OUTSKIRTS_ROAD = "NH648"  # Goes around the city's outskirts, not across it
FILLER_WORDS = re.compile(r"\b(the|and|of|bangalore|bengaluru|urban|ltd|pvt)\b")


def build_query(centers: list[tuple[float, float]]) -> str:
    nearby = (
        '["amenity"="school"]',
        '["amenity"="hospital"]',
        '["highway"="bus_stop"]',
        '["shop"~"^(supermarket|mall)$"]',
        '["leisure"="park"]',
    )
    parts = [
        f"nwr{tag}(around:{RADIUS_KM * 1000},{lat},{lon});"
        for tag in nearby
        for lat, lon in centers
    ]
    parts += [
        f'way["highway"~"^(motorway|trunk)$"](around:{ROAD_RADIUS_KM * 1000},{lat},{lon});'
        for lat, lon in centers
    ]
    parts.append(f'nwr["railway"="station"]["station"="subway"]({CITY_BOX});')
    parts.append(f'nwr["construction:station"="subway"]({CITY_BOX});')
    return f"[out:json][timeout:90];({''.join(parts)});out tags geom;"


def download(query: str) -> dict:
    """Ask each server in turn. Raises OSError if none of them answers."""
    body = urllib.parse.urlencode({"data": query}).encode()
    error: Exception | None = None
    for server in SERVERS:
        request = urllib.request.Request(server, body, {"User-Agent": "area-places-import/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=100) as response:
                return json.load(response)
        except (OSError, ValueError) as problem:
            error = problem
    raise OSError(f"OpenStreetMap could not be reached: {error}")


def get_type(tags: dict[str, str]) -> PlaceType | None:
    if tags.get("construction:station") == "subway":
        return PlaceType.METRO_UNDER_CONSTRUCTION
    if tags.get("railway") == "station" and tags.get("station") == "subway":
        return PlaceType.METRO
    if tags.get("highway") == "bus_stop":
        return PlaceType.BUS_STOP
    for key in ("amenity", "shop", "leisure"):
        if tags.get(key) in ("school", "hospital", "supermarket", "mall", "park"):
            return PlaceType(tags[key])
    return None


def ring_area(points: list[tuple[float, float]]) -> float:
    """Area in square metres inside a closed line of (latitude, longitude) points."""
    if len(points) < 3:
        return 0
    lat_0, lon_0 = points[0]
    across = METRES_PER_DEGREE * cos(radians(lat_0))
    flat = [((lon - lon_0) * across, (lat - lat_0) * METRES_PER_DEGREE) for lat, lon in points]
    pairs = zip(flat, flat[1:] + flat[:1])
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in pairs)) / 2


def join_lines(lines: list[list[tuple[float, float]]]) -> list[list[tuple[float, float]]]:
    """Join lines that share an end into closed rings. Large parks are drawn in pieces."""
    rings = []
    waiting = [line for line in lines if len(line) > 1]
    while waiting:
        ring = waiting.pop()
        while ring[0] != ring[-1]:
            match = next((line for line in waiting if ring[-1] in (line[0], line[-1])), None)
            if match is None:
                break
            waiting.remove(match)
            ring = ring + (match if match[0] == ring[-1] else match[::-1])[1:]
        if ring[0] == ring[-1]:
            rings.append(ring)
    return rings


def get_size(element: dict) -> int | None:
    """Size in square metres, or None if the map only has a point."""

    def points(shape: dict) -> list[tuple[float, float]]:
        return [(p["lat"], p["lon"]) for p in shape.get("geometry", []) if p]

    if element["type"] == "way":
        return round(ring_area(points(element)))
    if element["type"] == "relation":
        members = element.get("members", [])
        outer = [points(m) for m in members if m.get("role") != "inner"]
        inner = [points(m) for m in members if m.get("role") == "inner"]
        size = sum(map(ring_area, join_lines(outer))) - sum(map(ring_area, join_lines(inner)))
        return max(0, round(size))
    return None


def get_position(element: dict) -> tuple[float, float]:
    if "lat" in element:
        return element["lat"], element["lon"]
    box = element["bounds"]
    return (box["minlat"] + box["maxlat"]) / 2, (box["minlon"] + box["maxlon"]) / 2


def is_wanted(place: Place, tags: dict[str, str]) -> bool:
    """Leave out places that are tagged wrongly, private or too vague to trust."""
    name = place.name or ""
    match place.type:
        case PlaceType.SCHOOL:
            return bool(name) and not NOT_SCHOOL.search(name)
        case PlaceType.HOSPITAL:
            return bool(HOSPITAL.search(name)) and not NOT_GENERAL_HOSPITAL.search(name)
        case PlaceType.SUPERMARKET:
            return bool(name) and not CLOSED_SHOP.search(name)
        case PlaceType.MALL:
            # Malls marked with only a point were mostly single shops and even a hotel.
            return bool(name) and (place.size_sqm or 0) >= MIN_MALL_SQM
        case PlaceType.PARK:
            public = tags.get("access") not in ("private", "no", "customers")
            big_enough = (place.size_sqm or 0) >= MIN_PARK_SQM
            return public and big_enough and not NOT_PARK.search(name)
    return True


def simplify(name: str | None) -> str:
    """Reduce a name to its letters, so small spelling differences don't matter."""
    return re.sub(r"[\W_]+", "", FILLER_WORDS.sub(" ", (name or "").lower()))


def is_same_place(a: Place, b: Place) -> bool:
    if a.type != b.type:
        return False
    gap = distance_km(a.position, b.position)
    name_a, name_b = simplify(a.name), simplify(b.name)
    if a.type is PlaceType.BUS_STOP:  # Each side of the road has its own stop
        return gap <= (0.25 if name_a == name_b and name_a else 0.1)
    if not name_a or not name_b:
        return False
    return gap <= 0.4 and (name_a.startswith(name_b) or name_b.startswith(name_a))


def remove_duplicates(places: list[Place]) -> list[Place]:
    """Keep one of each place, preferring those drawn at full size."""
    kept: list[Place] = []
    for place in sorted(places, key=lambda p: (p.type, -(p.size_sqm or 0), not p.name, p.id)):
        if not any(is_same_place(place, other) for other in kept):
            kept.append(place)
    return kept


def clean(elements: list[dict]) -> list[Place]:
    """Turn raw OpenStreetMap data into places the app can trust."""
    places = []
    for element in elements:
        tags = element.get("tags", {})
        place_type = get_type(tags)
        if place_type is None:
            continue
        latitude, longitude = get_position(element)
        name = re.sub(r"\s*\(u/c\)", "", tags.get("name:en") or tags.get("name") or "").strip()
        place = Place(
            id=f"{element['type']}/{element['id']}",
            type=place_type,
            name=name or None,
            latitude=round(latitude, 5),
            longitude=round(longitude, 5),
            size_sqm=get_size(element) if place_type in (PlaceType.PARK, PlaceType.MALL) else None,
        )
        if is_wanted(place, tags):
            places.append(place)
    return remove_duplicates(places)


def find_main_roads(elements: list[dict], areas: dict[str, tuple[float, float]]) -> list[Place]:
    """The closest point of a ring road or highway to each area, if one is near enough."""
    roads = []
    for element in elements:
        tags = element.get("tags", {})
        name = tags.get("name:en") or tags.get("name") or ""
        if (
            tags.get("highway") in ("motorway", "trunk")
            and name
            and not NOT_MAIN_ROAD.search(name)
            and OUTSKIRTS_ROAD not in tags.get("ref", "")
        ):
            line = [(p["lat"], p["lon"]) for p in element["geometry"]]
            roads.append((f"way/{element['id']}", name, line))

    found = []
    for center in areas.values():
        points = [(closest_point(center, line), road_id, name) for road_id, name, line in roads]
        if not points:
            continue
        point, road_id, name = min(points, key=lambda item: distance_km(center, item[0]))
        if distance_km(center, point) <= ROAD_RADIUS_KM:
            found.append(
                Place(
                    id=road_id,
                    type=PlaceType.MAIN_ROAD,
                    name=name,
                    latitude=round(point[0], 5),
                    longitude=round(point[1], 5),
                )
            )
    return found


def to_text(city_places: CityPlaces) -> str:
    """JSON with one place on each line, so changes are easy to review."""
    content = city_places.model_dump(mode="json", exclude={"places"})
    head = json.dumps(content, ensure_ascii=False, indent=2)
    rows = ",\n".join(
        "    " + json.dumps(p.model_dump(mode="json", exclude_none=True), ensure_ascii=False)
        for p in city_places.places
    )
    return f'{head[:-2]},\n  "places": [\n{rows}\n  ]\n}}\n'


def main() -> None:
    prices = json.loads((SAMPLE_DATA_DIR / f"{DEFAULT_CITY}_prices.json").read_text("utf-8"))
    areas = {name: tuple(area["center"]) for name, area in prices["localities"].items()}
    data = download(build_query(list(areas.values())))
    if data.get("remark"):  # The server ran out of time and sent only part of the data
        raise SystemExit(f"Nothing saved, the download was incomplete: {data['remark']}")

    city_places = CityPlaces(
        source="OpenStreetMap contributors",
        source_url="https://www.openstreetmap.org/copyright",
        licence="Open Database License (ODbL) 1.0",
        source_date=data["osm3s"]["timestamp_osm_base"][:10],
        radius_km=RADIUS_KM,
        areas=areas,
        places=(*clean(data["elements"]), *find_main_roads(data["elements"], areas)),
    )
    PLACES_DIR.mkdir(exist_ok=True)
    path = PLACES_DIR / f"{DEFAULT_CITY}.json"
    path.write_text(to_text(city_places), encoding="utf-8")
    print(f"Saved {len(city_places.places)} of {len(data['elements'])} places to {path}")


if __name__ == "__main__":
    main()
