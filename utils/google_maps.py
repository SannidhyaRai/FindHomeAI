"""Google Maps links. These need no API key."""

from urllib.parse import urlencode


def directions_url(latitude: float, longitude: float) -> str:
    """Link to directions from the user's current location."""
    query = urlencode({"api": 1, "destination": f"{latitude},{longitude}"})
    return f"https://www.google.com/maps/dir/?{query}"
