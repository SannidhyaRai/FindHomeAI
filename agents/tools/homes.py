"""Scout's tools: search for homes, and widen a search that finds too few.

search_homes records what the user asked for. widen_search is the only way to
loosen it, and every change it makes is written down here in code. So the app can
always tell the user what changed, whatever the AI says.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from statistics import mean
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, Field

from config.settings import LAKH, MAX_PRICE_STRETCH, MIN_MATCHES, NEARBY_KM
from data.listing import Listing, Possession, PropertyType
from rag.embeddings import EmbeddingError
from utils.filters import BHK_AND_ABOVE, ListingFilters, SortBy, filter_listings, sort_listings
from utils.formatters import format_area, format_home_type, format_possession, format_price
from utils.geo import distance_km

_MAX_HOMES_FOR_AI = 8  # Keeps each request to the AI small

Bhk = Annotated[int, Field(ge=1, le=BHK_AND_ABOVE)]  # Gemini rejects a Literal of numbers
Limit = Literal["max_price", "localities", "bhk", "possession"]


class ToolError(Exception):
    """The AI used a tool wrongly. The message tells it how to fix that."""


class HomeIndex(Protocol):
    def search_homes(self, text: str, filters: ListingFilters, limit: int) -> list: ...


class SearchHomes(BaseModel):
    """Search homes for sale using exactly what the user asked for. Leave out anything they did not mention."""

    bhk: list[Bhk] = Field(
        default=[],
        description="Bedroom counts the user asked for. '3 BHK' is [3]. '2 or 3 BHK' is [2, 3]. "
        "4 means 4 or more, so only 'at least 3 BHK' is [3, 4].",
    )
    min_price_lakh: float | None = Field(
        default=None, gt=0, description="In lakh rupees. 1 crore is 100 lakh."
    )
    max_price_lakh: float | None = Field(
        default=None, gt=0, description="In lakh rupees. 1 crore is 100 lakh."
    )
    localities: list[str] = Field(
        default=[],
        description="Only names from the locality list, and only areas the user names. "
        "Being near a landmark, such as the airport, is a preference and not a locality.",
    )
    property_types: list[PropertyType] = Field(
        default=[],
        description="Only if the user names a type. 'Flat' means apartment. "
        "'Home', 'house' and 'property' name no type.",
    )
    possession: Possession | None = Field(
        default=None, description="ready means ready to move in. Only if the user mentions it."
    )
    preferences: str = Field(
        default="",
        description="Wishes about what the home is like, such as 'quiet, near a park', 'close to "
        "the airport' or 'has a pool'. These order the results but do not remove any.",
    )
    sort_by: SortBy | None = Field(
        default=None, description="Only if the user asks for an order, such as 'cheapest'."
    )
    firm_limits: list[Limit] = Field(
        default=[],
        description="Limits the user says must not change, such as 'strictly under 80 lakh' or "
        "'only in Hebbal' or 'only ready homes'.",
    )
    not_filtered: list[str] = Field(
        default=[],
        description="Hard requirements that no field above can enforce, in a few words each, such "
        "as 'at least 1,500 sq ft', 'east facing' or 'in Malleshwaram' (not on the locality list).",
    )


class WidenSearch(BaseModel):
    """Loosen the user's limits after search_homes found too few homes. Give every change at once, because they all apply to the original request."""

    max_price_lakh: float | None = Field(
        default=None, gt=0, description="New, higher maximum price in lakh rupees."
    )
    add_localities: list[str] = Field(default=[], description="Nearby localities to include.")
    add_bhk: list[Bhk] = Field(default=[], description="Extra bedroom counts to include.")
    any_possession: bool = Field(default=False, description="Drop the possession limit.")


@dataclass(frozen=True)
class HomeResults:
    request: ListingFilters  # What the user asked for
    used: ListingFilters  # What was searched. Differs from request after widening
    listings: tuple[Listing, ...]  # Homes that fit the request come first
    preferences: str = ""
    sort_by: SortBy | None = None
    firm_limits: frozenset[str] = frozenset()
    not_filtered: tuple[str, ...] = ()
    changes: tuple[str, ...] = ()
    preferences_used: bool = True


def _localities(names: Sequence[str], listings: Sequence[Listing]) -> frozenset[str]:
    known = {listing.locality.casefold(): listing.locality for listing in listings}
    unknown = [name for name in names if name.strip().casefold() not in known]
    if unknown:
        raise ToolError(
            f"No homes are listed in {', '.join(unknown)}. Known localities: "
            f"{', '.join(sorted(known.values()))}. Leave the unknown ones out, and put them in "
            "not_filtered."
        )
    return frozenset(known[name.strip().casefold()] for name in names)


def nearby_localities(wanted: frozenset[str], listings: Sequence[Listing]) -> dict[str, float]:
    """Localities close to any wanted one, with distances in km, nearest first."""
    centers = {
        name: (
            mean(home.latitude for home in listings if home.locality == name),
            mean(home.longitude for home in listings if home.locality == name),
        )
        for name in {listing.locality for listing in listings}
    }
    distances = {
        name: min(distance_km(center, centers[near]) for near in wanted)
        for name, center in centers.items()
        if wanted and name not in wanted
    }
    return {
        name: round(distance, 1)
        for name, distance in sorted(distances.items(), key=lambda item: item[1])
        if distance <= NEARBY_KM
    }


def _find(results: HomeResults, listings: Sequence[Listing], index: HomeIndex) -> HomeResults:
    """Run the search described by results.used, and put homes that fit the request first."""
    preferences_used = True
    if results.preferences and results.sort_by is None:
        try:
            matches = index.search_homes(results.preferences, results.used, len(listings))
            found = [match.listing for match in matches]
        except EmbeddingError:
            preferences_used = False
    if results.sort_by is not None or not results.preferences or not preferences_used:
        found = sort_listings(
            filter_listings(listings, results.used), results.sort_by or SortBy.PRICE_LOW
        )
    found.sort(key=lambda listing: bool(outside_request(listing, results.request)))
    return replace(results, listings=tuple(found), preferences_used=preferences_used)


def search_homes(args: SearchHomes, listings: Sequence[Listing], index: HomeIndex) -> HomeResults:
    low = None if args.min_price_lakh is None else round(args.min_price_lakh * LAKH)
    high = None if args.max_price_lakh is None else round(args.max_price_lakh * LAKH)
    if low is not None and high is not None and low > high:
        raise ToolError("min_price_lakh is higher than max_price_lakh.")
    request = ListingFilters(
        bhk=frozenset(args.bhk),
        min_price=low,
        max_price=high,
        localities=_localities(args.localities, listings),
        property_types=frozenset(args.property_types),
        possession=args.possession,
    )
    results = HomeResults(
        request=request,
        used=request,
        listings=(),
        preferences=args.preferences.strip(),
        sort_by=args.sort_by,
        firm_limits=frozenset(args.firm_limits),
        not_filtered=tuple(text.strip() for text in args.not_filtered if text.strip()),
    )
    return _find(results, listings, index)


def widen_search(
    args: WidenSearch, previous: HomeResults, listings: Sequence[Listing], index: HomeIndex
) -> HomeResults:
    request, firm = previous.request, previous.firm_limits
    fits = [home for home in previous.listings if not outside_request(home, request)]
    if len(fits) >= MIN_MATCHES:
        raise ToolError(f"{len(fits)} homes already fit the request, so it can't be widened.")

    used, changes = request, []

    def check(limit: Limit, is_set: bool) -> None:
        if limit in firm:
            raise ToolError(f"The user said {limit} must not change.")
        if not is_set:
            raise ToolError(f"The user set no {limit} limit, so there is nothing to widen.")

    if args.max_price_lakh is not None:
        check("max_price", request.max_price is not None)
        price, highest = round(args.max_price_lakh * LAKH), _highest_price(request)
        if not request.max_price < price <= highest:
            raise ToolError(
                f"max_price_lakh must be above {request.max_price / LAKH:g} "
                f"and at most {highest / LAKH:g}."
            )
        used = replace(used, max_price=price)
        changes.append(
            f"Raised the maximum price from {format_price(request.max_price)} "
            f"to {format_price(price)}"
        )
    if args.add_localities:
        check("localities", bool(request.localities))
        added = _localities(args.add_localities, listings) - request.localities
        too_far = added - nearby_localities(request.localities, listings).keys()
        if too_far:
            raise ToolError(f"Not close enough to add: {', '.join(sorted(too_far))}.")
        if added:
            used = replace(used, localities=request.localities | added)
            changes.append(f"Added nearby {' and '.join(sorted(added))}")
    if args.add_bhk:
        check("bhk", bool(request.bhk))
        extra = frozenset(args.add_bhk) - request.bhk
        if extra:
            used = replace(used, bhk=request.bhk | extra)
            changes.append(f"Included {format_bhk(extra)} homes")
    if args.any_possession:
        check("possession", request.possession is not None)
        used = replace(used, possession=None)
        kind = "ready to move" if request.possession is Possession.READY else "under construction"
        changes.append(f"Included homes that are not listed as {kind}")

    if not changes:
        raise ToolError("Nothing was widened. Give at least one change.")
    return _find(replace(previous, used=used, changes=tuple(changes)), listings, index)


def _highest_price(request: ListingFilters) -> int:
    return round(request.max_price * MAX_PRICE_STRETCH)


def outside_request(listing: Listing, request: ListingFilters) -> list[str]:
    """How a home differs from what the user asked for, in words."""
    reasons = []
    if request.max_price is not None and listing.price and listing.price > request.max_price:
        reasons.append(f"{format_price(listing.price - request.max_price)} over your budget")
    if request.localities and listing.locality not in request.localities:
        reasons.append(f"in {listing.locality}, not {' or '.join(sorted(request.localities))}")
    if request.bhk and (listing.bhk is None or min(listing.bhk, BHK_AND_ABOVE) not in request.bhk):
        reasons.append(f"not {format_bhk(request.bhk)}")
    if request.possession is not None and listing.possession != request.possession:
        reasons.append(
            "possession not available"
            if listing.possession is None
            else format_possession(listing.possession, listing.possession_date).lower()
        )
    return reasons


def format_bhk(bhk: frozenset[int]) -> str:
    names = [f"{n}+" if n == BHK_AND_ABOVE else str(n) for n in sorted(bhk)]
    return " or ".join(names) + " BHK"


def format_filters(filters: ListingFilters) -> str:
    """One line describing the filters, such as '2 BHK · up to ₹80.00 Lakh · Whitefield'."""
    parts = []
    if filters.bhk:
        parts.append(format_bhk(filters.bhk))
    if filters.property_types:
        parts.append(" or ".join(sorted(kind.value for kind in filters.property_types)))
    if filters.min_price is not None and filters.max_price is not None:
        parts.append(f"{format_price(filters.min_price)} to {format_price(filters.max_price)}")
    elif filters.min_price is not None:
        parts.append(f"from {format_price(filters.min_price)}")
    elif filters.max_price is not None:
        parts.append(f"up to {format_price(filters.max_price)}")
    if filters.localities:
        parts.append(", ".join(sorted(filters.localities)))
    if filters.possession is not None:
        parts.append(format_possession(filters.possession, None).split(" (")[0].lower())
    return " · ".join(parts) or "all homes"


def _ways_to_widen(results: HomeResults, listings: Sequence[Listing]) -> list[str]:
    """What each single change would add, so the AI can choose without any maths."""
    request, firm = results.request, results.firm_limits
    now = len(filter_listings(listings, request))
    options: list[tuple[str, ListingFilters]] = []
    if request.max_price is not None and "max_price" not in firm:
        for stretch in (1.1, MAX_PRICE_STRETCH):
            price = round(request.max_price * stretch)
            options.append((f"max_price_lakh={price / LAKH:g}", replace(request, max_price=price)))
    if "localities" not in firm:
        for name, distance in nearby_localities(request.localities, listings).items():
            wider = replace(request, localities=request.localities | {name})
            options.append((f"add_localities=['{name}'] ({distance} km away)", wider))
    if request.bhk and "bhk" not in firm:
        for size in sorted({n + step for n in request.bhk for step in (-1, 1)} - request.bhk):
            if 1 <= size <= BHK_AND_ABOVE:
                options.append((f"add_bhk=[{size}]", replace(request, bhk=request.bhk | {size})))
    if request.possession is not None and "possession" not in firm:
        options.append(("any_possession=true", replace(request, possession=None)))
    gains = [(name, len(filter_listings(listings, wider)) - now) for name, wider in options]
    return [f"{name} adds {gain}" for name, gain in gains if gain > 0]


def _count_unpriced(results: HomeResults, listings: Sequence[Listing]) -> int:
    """Homes hidden only because the source gives no price."""
    if results.request.min_price is None and results.request.max_price is None:
        return 0
    any_price = replace(results.request, min_price=None, max_price=None)
    return sum(home.price is None for home in filter_listings(listings, any_price))


def describe(results: HomeResults, listings: Sequence[Listing]) -> dict:
    """What the AI gets to see after a tool runs."""
    homes = []
    for home in results.listings[:_MAX_HOMES_FOR_AI]:
        details = {
            "title": home.title,
            "type": format_home_type(home),
            "locality": home.locality,
            "price": format_price(home.price),
            "area": format_area(home.area_sqft),
            "possession": format_possession(home.possession, home.possession_date),
            "description": home.description or "Not available",
            "amenities": ", ".join(home.amenities) or "Not available",
        }
        if reasons := outside_request(home, results.request):
            details["outside_request"] = ", ".join(reasons)
        homes.append(details)

    summary = {
        "searched": format_filters(results.used),
        "homes_found": len(results.listings),
        "homes": homes,
    }
    if results.changes:
        summary["changes_made"] = list(results.changes)
    if results.preferences:
        summary["about_preferences"] = (
            f"'{results.preferences}' only set the order. Some of these homes may not have it, "
            "so check each home's details before saying it does."
        )
    if results.not_filtered:
        summary["not_filtered"] = list(results.not_filtered)
    if unpriced := _count_unpriced(results, listings):
        summary["fits_but_price_not_listed"] = unpriced
    if len(results.listings) < MIN_MATCHES and not results.changes:
        options = _ways_to_widen(results, listings)
        summary["ways_to_widen"] = options or "None. Tell the user nothing close was found."
        if options:
            summary["next_step"] = "Call WidenSearch now with the smallest useful change."
    return summary
