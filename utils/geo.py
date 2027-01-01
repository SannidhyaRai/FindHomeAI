"""Distances between places."""

from math import asin, cos, hypot, inf, radians, sin, sqrt

EARTH_RADIUS_KM = 6371


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Straight-line distance between two (latitude, longitude) points."""
    lat_a, lon_a, lat_b, lon_b = map(radians, (*a, *b))
    h = sin((lat_b - lat_a) / 2) ** 2 + cos(lat_a) * cos(lat_b) * sin((lon_b - lon_a) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * asin(sqrt(h))


def closest_point(
    place: tuple[float, float], line: list[tuple[float, float]]
) -> tuple[float, float]:
    """The point on a line, such as a road, that is closest to a place."""
    lat_0, lon_0 = place
    shrink = cos(radians(lat_0))  # A degree of longitude is shorter than one of latitude
    flat = [((lon - lon_0) * shrink, lat - lat_0) for lat, lon in line]
    best, best_distance = flat[0], inf
    for (x1, y1), (x2, y2) in zip(flat, flat[1:]):
        dx, dy = x2 - x1, y2 - y1
        length = dx * dx + dy * dy
        along = min(1, max(0, -(x1 * dx + y1 * dy) / length)) if length else 0
        x, y = x1 + along * dx, y1 + along * dy
        if hypot(x, y) < best_distance:
            best, best_distance = (x, y), hypot(x, y)
    return lat_0 + best[1], lon_0 + best[0] / shrink
