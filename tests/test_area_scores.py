"""Known places in, expected scores out."""

import pytest

from data.places import CityPlaces, Place, PlaceType
from utils.area_scores import (
    WEIGHTS,
    CategoryScore,
    get_overall,
    score_amount,
    score_area,
    score_distance,
)

CENTER = (12.97, 77.60)
KM = 1 / 111.195  # One kilometre north, in degrees


def make_places(kind: PlaceType, *distances: float, size_sqm: int | None = None) -> list[Place]:
    return [
        Place(
            id=f"node/{number}",
            type=kind,
            name=f"{kind.value} {number}",
            latitude=CENTER[0] + km * KM,
            longitude=CENTER[1],
            size_sqm=size_sqm,
        )
        for number, km in enumerate(distances)
    ]


def make_city(*groups: list[Place]) -> CityPlaces:
    return CityPlaces(
        source="Test",
        source_url="https://example.com",
        licence="Test",
        source_date="2026-01-01",
        radius_km=3,
        areas={"Testpur": CENTER},
        places=tuple(place for group in groups for place in group),
    )


def get_category(city: CityPlaces, name: str) -> CategoryScore:
    return next(c for c in score_area("Testpur", city).categories if c.name == name)


@pytest.mark.parametrize(
    ("amount", "expected"), [(0, 0), (15, 0.5), (60, 1), (500, 1), (-1, 0)]
)
def test_amount_grows_slower_and_stops_at_plenty(amount, expected):
    assert score_amount(amount, plenty=60) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("km", "expected"), [(0, 1), (1, 1), (2, 0.5), (3, 0), (9, 0), (None, 0)]
)
def test_distance_falls_from_near_to_far(km, expected):
    assert score_distance(km, near=1, far=3) == pytest.approx(expected)


def test_schools_count_only_within_two_km():
    city = make_city(make_places(PlaceType.SCHOOL, *[1.0] * 15, 2.5, 2.9))
    schools = get_category(city, "Schools")
    assert schools.score == 5.0
    assert schools.reasons == ("15 schools within 2 km",)


def test_healthcare_adds_choice_and_distance():
    # 15 of 60 gives half of 5 points, and 1.75 km is halfway from 0.5 to 3 km.
    city = make_city(make_places(PlaceType.HOSPITAL, *[1.75] * 15))
    healthcare = get_category(city, "Healthcare")
    assert healthcare.score == 5.0
    assert healthcare.reasons[0] == "15 hospitals within 3 km"
    assert healthcare.reasons[1].startswith("Nearest is hospital 0, 1.")


def test_connectivity_adds_metro_road_and_buses():
    # Each part gets half marks: 2.75 km is halfway from 0.5 to 5 km, 2.25 km is
    # halfway from 0.5 to 4 km, and 5 is a quarter of 20 stops.
    city = make_city(
        make_places(PlaceType.METRO, 2.75),
        make_places(PlaceType.MAIN_ROAD, 2.25),
        make_places(PlaceType.BUS_STOP, *[0.5] * 5),
    )
    assert get_category(city, "Connectivity").score == 5.0


def test_a_road_too_far_away_is_not_named():
    city = make_city(
        make_places(PlaceType.METRO, 0.5),
        make_places(PlaceType.MAIN_ROAD, 5.2),
        make_places(PlaceType.BUS_STOP, 9),
    )
    connectivity = get_category(city, "Connectivity")
    assert connectivity.score == 6.0
    assert connectivity.reasons[1] == "No ring road or highway within 5 km"


def test_metro_being_built_is_mentioned_but_not_scored():
    built = [
        make_places(PlaceType.METRO, 4),
        make_places(PlaceType.MAIN_ROAD, 1),
        make_places(PlaceType.BUS_STOP, 0.5),
    ]
    before = get_category(make_city(*built), "Connectivity")
    coming = make_places(PlaceType.METRO_UNDER_CONSTRUCTION, 0.4)
    after = get_category(make_city(*built, coming), "Connectivity")
    assert after.score == before.score
    assert "being built 0.4 km away (not in the score)" in after.reasons[-1]


def test_second_line_at_an_open_station_is_not_a_new_station():
    open_station = make_places(PlaceType.METRO, 2.2)
    second_line = open_station[0].model_copy(
        update={"type": PlaceType.METRO_UNDER_CONSTRUCTION, "latitude": CENTER[0] + 2 * KM}
    )
    city = make_city(
        open_station,
        [second_line],
        make_places(PlaceType.MAIN_ROAD, 1),
        make_places(PlaceType.BUS_STOP, 0.5),
    )
    assert len(get_category(city, "Connectivity").reasons) == 3


def test_shopping_adds_supermarkets_and_mall():
    city = make_city(
        make_places(PlaceType.SUPERMARKET, *[0.5] * 10), make_places(PlaceType.MALL, 2)
    )
    assert get_category(city, "Shopping").score == 8.0


def test_mall_beyond_the_collected_distance_is_not_named():
    city = make_city(make_places(PlaceType.SUPERMARKET, 0.5), make_places(PlaceType.MALL, 4))
    assert get_category(city, "Shopping").reasons[1] == "No mall found nearby"


def test_green_spaces_add_number_and_size():
    # 15 parks give 5 points. Together they cover 12.5 of 50 hectares, which gives 2.5.
    parks = make_places(PlaceType.PARK, *[0.5] * 15, size_sqm=125_000 // 15)
    green = get_category(make_city(parks), "Green spaces")
    assert green.score == 7.5
    assert green.reasons == (
        "15 public parks within 1 km",
        "12 hectares of parkland within 2 km",
    )


def test_none_nearby_scores_zero_when_the_city_has_some():
    city = make_city(make_places(PlaceType.SCHOOL, 9))
    schools = get_category(city, "Schools")
    assert schools.score == 0
    assert schools.reasons == ("No schools within 2 km",)


def test_missing_data_is_not_available_rather_than_zero():
    result = score_area("Testpur", make_city())
    assert result.overall is None
    assert all(category.score is None for category in result.categories)


def test_safety_and_growth_are_never_scored():
    city = make_city(make_places(PlaceType.SCHOOL, 1))
    for name in ("Safety", "Growth"):
        assert get_category(city, name).score is None


def test_overall_uses_only_available_categories():
    categories = (
        CategoryScore("Schools", 10, ()),  # Weight 15
        CategoryScore("Shopping", 5, ()),  # Weight 10
        CategoryScore("Safety", None, ()),
    )
    assert get_overall(categories) == 8.0


def test_weights_cover_every_category():
    names = [category.name for category in score_area("Testpur", make_city()).categories]
    assert names == list(WEIGHTS)
    assert sum(WEIGHTS.values()) == 100


def test_unknown_area_is_an_error():
    with pytest.raises(KeyError):
        score_area("Atlantis", make_city())
