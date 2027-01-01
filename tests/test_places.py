"""Cleaning OpenStreetMap data, and checks on the saved places."""

import io
import json

import pytest

from config.settings import DEFAULT_CITY
from data import import_places
from data.import_places import (
    build_query,
    clean,
    find_main_roads,
    get_size,
    join_lines,
    ring_area,
    to_text,
)
from data.loader import load_sample_listings
from data.places import ROAD_RADIUS_KM, CityPlaces, PlaceType, load_city_places, load_places
from utils.area_scores import score_area
from utils.geo import closest_point, distance_km

KM = 1 / 111.195


def node(tags: dict, number: int = 1, km: float = 0) -> dict:
    return {"type": "node", "id": number, "lat": 12.97 + km * KM, "lon": 77.6, "tags": tags}


def building(tags: dict, metres: float, number: int = 1) -> dict:
    """A square with sides of the given length."""
    side = metres / 1000 * KM
    corners = [(0, 0), (0, side), (side, side), (side, 0), (0, 0)]
    return {
        "type": "way",
        "id": number,
        "bounds": {"minlat": 0, "minlon": 0, "maxlat": side, "maxlon": side},
        "geometry": [{"lat": lat, "lon": lon} for lat, lon in corners],
        "tags": tags,
    }


def in_india(element: dict) -> dict:
    """Move a building from 0, 0 to Bangalore."""
    for point in element["geometry"]:
        point["lat"] += 12.97
        point["lon"] += 77.6
    for key in element["bounds"]:
        element["bounds"][key] += 12.97 if "lat" in key else 77.6
    return element


@pytest.mark.parametrize(
    ("tags", "kept"),
    [
        ({"amenity": "school", "name": "Bangalore High School"}, True),
        ({"amenity": "school", "name": "Holy Cross School & College"}, True),
        ({"amenity": "school", "name": "Bangalore Montessori High School"}, True),
        ({"amenity": "school", "name": "Prarthana School"}, True),
        ({"amenity": "school", "name": "Raghav's Coaching Centre"}, False),
        ({"amenity": "school", "name": "Nathaniel School of Music"}, False),
        ({"amenity": "school", "name": "Meraki School Of Art"}, False),
        ({"amenity": "school", "name": "Sri Ram Driving School"}, False),
        ({"amenity": "school", "name": "BBMP College"}, False),
        ({"amenity": "school"}, False),
        ({"amenity": "hospital", "name": "Manipal Hospital"}, True),
        ({"amenity": "hospital", "name": "Cloudnine"}, True),
        ({"amenity": "hospital", "name": "Srinivasa Nursing Home"}, True),
        ({"amenity": "hospital", "name": "Prerana Dental Clinic"}, False),
        ({"amenity": "hospital", "name": "Nethradhama Superspeciality Eye Hospital"}, False),
        ({"amenity": "hospital", "name": "Apollo Pharmacy"}, False),
        ({"amenity": "hospital", "name": "touchwood"}, False),
        ({"shop": "supermarket", "name": "Reliance Fresh"}, True),
        ({"shop": "supermarket", "name": "Big Bazaar"}, False),
        ({"shop": "mall", "name": "Davanam Sarovar Portico Suites"}, False),  # Only a point
        ({"railway": "station", "name": "Hebbal"}, False),  # Ordinary train station
        ({"railway": "station", "station": "subway", "name": "Trinity"}, True),
        ({"highway": "bus_stop"}, True),
        ({"amenity": "cafe", "name": "Cafe"}, False),
    ],
)
def test_wrongly_tagged_places_are_left_out(tags, kept):
    assert bool(clean([node(tags)])) == kept


@pytest.mark.parametrize(
    ("tags", "metres", "kept"),
    [
        ({"shop": "mall", "name": "Big Mall"}, 100, True),
        ({"shop": "mall", "name": "Max"}, 20, False),
        ({"leisure": "park"}, 50, True),
        ({"leisure": "park"}, 20, False),
        ({"leisure": "park", "access": "private"}, 50, False),
        ({"leisure": "park", "name": "Carmel School"}, 50, False),
    ],
)
def test_malls_and_parks_need_enough_space(tags, metres, kept):
    assert bool(clean([in_india(building(tags, metres))])) == kept


def test_metro_being_built_is_kept_apart():
    tags = {"construction:station": "subway", "name": "HSR Layout (u/c)"}
    [place] = clean([node(tags)])
    assert place.type is PlaceType.METRO_UNDER_CONSTRUCTION
    assert place.name == "HSR Layout"


@pytest.mark.parametrize(
    ("first", "second", "km", "left"),
    [
        ("Narayana e-Techno School", "Narayana E-techno school", 0.1, 1),
        ("Holy Cross School", "Holy Cross School & College", 0.1, 1),
        ("Holy Cross School", "Holy Cross School", 1, 2),  # Two branches
        ("Carmel School", "Cauvery School", 0.1, 2),
    ],
)
def test_repeated_places_are_counted_once(first, second, km, left):
    schools = [
        node({"amenity": "school", "name": first}, 1),
        node({"amenity": "school", "name": second}, 2, km),
    ]
    assert len(clean(schools)) == left


def test_bus_stops_across_the_road_are_one():
    stops = [
        node({"highway": "bus_stop", "name": "Main Road"}, 1),
        node({"highway": "bus_stop", "name": "Main Road"}, 2, 0.2),
        node({"highway": "bus_stop"}, 3, 0.05),
        node({"highway": "bus_stop", "name": "Temple"}, 4, 0.6),
    ]
    assert len(clean(stops)) == 2


def test_size_of_a_square():
    assert get_size(building({}, 100)) == pytest.approx(10_000, rel=0.01)
    assert ring_area([(0, 0), (1, 1)]) == 0


def test_large_park_drawn_in_pieces():
    pieces = [[(0, 0), (0, 1)], [(1, 1), (0, 1)], [(1, 1), (1, 0), (0, 0)]]
    [ring] = join_lines(pieces)
    assert ring[0] == ring[-1]
    assert set(ring) == {(0, 0), (0, 1), (1, 1), (1, 0)}
    assert join_lines([[(0, 0), (0, 1)]]) == []  # Never closes


def test_lake_inside_a_park_is_not_counted():
    outside, lake = building({}, 100), building({}, 50)
    park = {
        "type": "relation",
        "members": [
            {"role": "outer", "geometry": outside["geometry"]},
            {"role": "inner", "geometry": lake["geometry"]},
        ],
    }
    assert get_size(park) == pytest.approx(7_500, rel=0.01)


def test_second_server_is_used_when_the_first_fails(monkeypatch):
    asked = []

    def answer(request, timeout):
        asked.append(request.full_url)
        if len(asked) == 1:
            raise OSError("busy")
        return io.BytesIO(b'{"elements": []}')

    monkeypatch.setattr(import_places.urllib.request, "urlopen", answer)
    assert import_places.download("query") == {"elements": []}
    assert asked == list(import_places.SERVERS)


def test_error_when_no_server_answers(monkeypatch):
    def fail(request, timeout):
        raise OSError("busy")

    monkeypatch.setattr(import_places.urllib.request, "urlopen", fail)
    with pytest.raises(OSError, match="could not be reached"):
        import_places.download("query")


def test_query_covers_every_area():
    query = build_query([((12.9, 77.6), 0), ((13.0, 77.5), 1.5)])
    assert query.count("12.9,77.6") == query.count("13.0,77.5") == 6
    assert query.count("around:3000,12.9") == query.count("around:4500,13.0") == 5


def road(name: str, km: float, number: int = 1, **tags) -> dict:
    """A road running east to west, the given distance north of the area."""
    ends = [{"lat": 12.97 + km * KM, "lon": lon} for lon in (77.5, 77.7)]
    tags = {"highway": "trunk", "name": name, **tags}
    return {"type": "way", "id": number, "geometry": ends, "tags": tags}


def test_closest_point_is_on_the_line_and_not_just_at_its_ends():
    line = [(13.0, 77.5), (13.0, 77.7)]
    assert closest_point((12.97, 77.6), line) == pytest.approx((13.0, 77.6))
    assert closest_point((12.97, 77.9), line) == pytest.approx((13.0, 77.7))


def test_nearest_usable_main_road_is_found():
    elements = [
        road("Hebbal Flyover", 0.1, 1),
        road("Dabaspete - Hosur Highway", 0.2, 2, ref="NH648"),
        road("Main Street", 0.3, 3, highway="primary"),
        road("Outer Ring Road", 1, 4),
        road("Hosur Road", 2, 5),
    ]
    [found] = find_main_roads(elements, [(12.97, 77.6)])
    assert found.name == "Outer Ring Road"
    assert distance_km(found.position, (12.97, 77.6)) == pytest.approx(1, abs=0.01)


def test_far_or_missing_main_roads_are_left_out():
    assert find_main_roads([road("Hosur Road", 6)], [(12.97, 77.6)]) == []
    assert find_main_roads([], [(12.97, 77.6)]) == []


def test_only_places_near_an_area_or_home_are_kept():
    tags = {"amenity": "school", "name": "Oak School"}
    elements = [node(tags, 1, km=2), node(tags, 2, km=9), node(tags, 3, km=20)]
    points = [(12.97, 77.6), (12.97 + 7 * KM, 77.6)]
    assert [place.id for place in clean(elements, points)] == ["node/1", "node/2"]


@pytest.fixture(scope="module")
def saved() -> CityPlaces:
    return load_city_places(DEFAULT_CITY)


def test_saved_file_can_be_written_and_read_again(saved, tmp_path):
    path = tmp_path / "places.json"
    path.write_text(to_text(saved), encoding="utf-8")
    assert load_places(path) == saved


def test_saved_places_credit_openstreetmap(saved):
    assert "OpenStreetMap" in saved.source
    assert "ODbL" in saved.licence


def test_every_home_is_in_an_area_with_places(saved):
    assert {home.locality for home in load_sample_listings(DEFAULT_CITY)} == set(saved.areas)


def test_saved_places_are_unique_and_close_to_an_area_or_home(saved):
    # Two areas can be closest to different points of the same road.
    assert len({(place.id, place.position) for place in saved.places}) == len(saved.places)
    homes = [(home.latitude, home.longitude) for home in load_sample_listings(DEFAULT_CITY)]
    metro = (PlaceType.METRO, PlaceType.METRO_UNDER_CONSTRUCTION)
    for place in saved.places:
        if place.type in metro:
            continue
        nearest = min(distance_km(place.position, p) for p in [*saved.areas.values(), *homes])
        # Large parks can reach into an area while their middle is further away.
        extra = {PlaceType.PARK: 1, PlaceType.MAIN_ROAD: ROAD_RADIUS_KM - saved.radius_km}
        limit = saved.radius_km + extra.get(place.type, 0.3)
        assert nearest <= limit, place


def test_every_area_can_be_scored(saved):
    scores = [score_area(area, saved) for area in saved.areas]
    for result in scores:
        assert 0 <= result.overall <= 10
        for category in result.categories[:5]:
            assert category.score is not None and 0 <= category.score <= 10
    # Scores are only useful if they tell areas apart.
    overall = [result.overall for result in scores]
    assert max(overall) - min(overall) >= 3


def test_saved_file_is_plain_json(saved):
    assert json.loads(to_text(saved))["source_date"] == saved.source_date.isoformat()
