"""The standard listing format. Every data source is converted to this."""

from datetime import date
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class PropertyType(StrEnum):
    APARTMENT = "apartment"
    VILLA = "villa"
    PLOT = "plot"


class Possession(StrEnum):
    READY = "ready"
    UNDER_CONSTRUCTION = "under_construction"


class Listing(BaseModel):
    """One property for sale. None means the source did not give that detail."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: Text
    title: Text
    property_type: PropertyType
    city: Text  # Key in settings.CITIES
    locality: Text

    # Limits cover India, to catch swapped or missing coordinates.
    latitude: float = Field(ge=6, le=38)
    longitude: float = Field(ge=68, le=98)

    price: int | None = Field(default=None, ge=100_000)  # Whole rupees
    area_sqft: int | None = Field(default=None, ge=100)
    bhk: int | None = Field(default=None, ge=1, le=10)

    builder: Text | None = None
    floor: int | None = Field(default=None, ge=0)
    facing: Text | None = None
    amenities: tuple[Text, ...] = ()
    possession: Possession | None = None
    possession_date: date | None = None  # Expected completion
    rera_id: Text | None = None
    description: Text | None = None

    source: Text
    source_date: date
    source_url: Text | None = None
    is_sample: bool

    @model_validator(mode="after")
    def check_plot(self) -> "Listing":
        if self.property_type is PropertyType.PLOT and (
            self.bhk is not None or self.floor is not None
        ):
            raise ValueError("a plot cannot have a BHK or floor")
        return self

    @property
    def price_per_sqft(self) -> int | None:
        if self.price is None or self.area_sqft is None:
            return None
        return round(self.price / self.area_sqft)
