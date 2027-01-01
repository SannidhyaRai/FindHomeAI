"""Real places near each area, saved from OpenStreetMap."""

import json
from datetime import date
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from config.settings import PLACES_DIR
from data.listing import Text

ROAD_RADIUS_KM = 5  # How far from each area's centre and each home main roads were collected


class PlaceType(StrEnum):
    SCHOOL = "school"
    HOSPITAL = "hospital"
    METRO = "metro"
    METRO_UNDER_CONSTRUCTION = "metro_under_construction"
    BUS_STOP = "bus_stop"
    MAIN_ROAD = "main_road"  # The closest point of a ring road or highway
    SUPERMARKET = "supermarket"
    MALL = "mall"
    PARK = "park"


class Place(BaseModel):
    """One place on the map. The id is its OpenStreetMap page, such as way/123."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^(node|way|relation)/\d+$")
    type: PlaceType
    name: Text | None = None  # Small parks and bus stops often have none
    latitude: float = Field(ge=6, le=38)
    longitude: float = Field(ge=68, le=98)
    size_sqm: int | None = Field(default=None, ge=0)  # Parks and malls only

    @property
    def position(self) -> tuple[float, float]:
        return self.latitude, self.longitude


class CityPlaces(BaseModel):
    """Everything saved for one city."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source: Text
    source_url: Text
    licence: Text
    source_date: date
    radius_km: float = Field(gt=0)  # Collected this far from each area's centre and each home
    areas: dict[str, tuple[float, float]]
    places: tuple[Place, ...]


def load_places(path: Path) -> CityPlaces:
    """Read and validate a places file. Raises ValueError if anything is wrong."""
    return CityPlaces.model_validate(json.loads(path.read_text(encoding="utf-8")))


def load_city_places(city: str) -> CityPlaces:
    return load_places(PLACES_DIR / f"{city}.json")
