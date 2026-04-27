"""Routing & geocoding abstraction.

The MVP uses Nominatim (OpenStreetMap) for geocoding and a haversine-based
straight-line estimation for the route geometry, which is enough for an
HOS-focused application. The interfaces below are kept narrow so a real
turn-by-turn provider (OSRM, Mapbox, etc.) can be plugged in later without
touching the planner.
"""

from __future__ import annotations

import json
import math
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import List, Optional, Protocol

from .models import Location, RouteLeg

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "eld-trip-planner/1.0 (assessment)"
EARTH_RADIUS_MILES = 3958.7613


class GeocodingError(Exception):
    pass


class RoutingError(Exception):
    pass


class Geocoder(Protocol):
    def geocode(self, query: str) -> Location: ...


class Router(Protocol):
    def route(self, origin: Location, destination: Location) -> RouteLeg: ...


@dataclass
class NominatimGeocoder:
    timeout_seconds: float = 6.0

    def geocode(self, query: str) -> Location:
        results = self._search(query, limit=1)
        if not results:
            raise GeocodingError(f"No results for '{query}'")
        return results[0]

    def search(self, query: str, limit: int = 5) -> List[Location]:
        """Return up to `limit` matching locations for typeahead/autocomplete.
        Empty queries short-circuit to an empty list."""
        if not query or not query.strip():
            return []
        try:
            return self._search(query.strip(), limit=limit)
        except GeocodingError:
            return []

    def _search(self, query: str, limit: int) -> List[Location]:
        params = urllib.parse.urlencode({
            "q": query,
            "format": "json",
            "limit": max(1, min(10, limit)),
            "addressdetails": 1,
        })
        req = urllib.request.Request(
            f"{NOMINATIM_URL}?{params}", headers={"User-Agent": USER_AGENT}
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            raise GeocodingError(f"Geocoding failed for '{query}': {exc}") from exc

        results: List[Location] = []
        for hit in payload:
            addr = hit.get("address", {})
            city = addr.get("city") or addr.get("town") or addr.get("village")
            state = addr.get("state")
            results.append(Location(
                label=hit.get("display_name", query),
                latitude=float(hit["lat"]),
                longitude=float(hit["lon"]),
                city=city,
                state=_state_abbreviation(state) if state else None,
            ))
        return results


def haversine_miles(
    lat1: float, lon1: float, lat2: float, lon2: float
) -> float:
    rlat1, rlat2 = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(rlat1) * math.cos(rlat2) * math.sin(dlon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return EARTH_RADIUS_MILES * c


@dataclass
class HaversineRouter:
    """Straight-line router. Distance is multiplied by a road factor to
    approximate real driving distance, and duration uses an average speed."""

    average_speed_mph: float = 55.0
    road_factor: float = 1.18  # rough USA highway detour factor

    def route(self, origin: Location, destination: Location) -> RouteLeg:
        if (
            origin.latitude is None
            or origin.longitude is None
            or destination.latitude is None
            or destination.longitude is None
        ):
            raise RoutingError("Both endpoints must be geocoded before routing")

        straight = haversine_miles(
            origin.latitude,
            origin.longitude,
            destination.latitude,
            destination.longitude,
        )
        miles = straight * self.road_factor
        minutes = int(round(miles / self.average_speed_mph * 60))
        polyline = [
            [origin.latitude, origin.longitude],
            [destination.latitude, destination.longitude],
        ]
        return RouteLeg(
            origin=origin,
            destination=destination,
            distance_miles=miles,
            duration_minutes=minutes,
            polyline=polyline,
        )


@dataclass
class OSRMRouter:
    """Real-roads router that calls OSRM (Open Source Routing Machine).

    Returns the actual driving geometry as `[lat, lng]` pairs (matching the
    rest of the codebase) plus the route's true distance in miles and
    duration in minutes.

    On failure (timeout, rate limit, network error, OSRM error code) the
    router transparently falls back to a `HaversineRouter` so a planning
    request never crashes because of an external service. The boolean
    `fallback_used` is set to True on the active instance whenever a leg
    was resolved by the fallback router, so the planner can surface a
    warning to the user.
    """

    base_url: str = "https://router.project-osrm.org"
    timeout_seconds: float = 14.0
    profile: str = "driving"
    fallback: "Router" = None  # type: ignore[assignment]
    fallback_used: bool = False

    METERS_PER_MILE: float = 1609.344

    def route(self, origin: Location, destination: Location) -> RouteLeg:
        if (
            origin.latitude is None
            or origin.longitude is None
            or destination.latitude is None
            or destination.longitude is None
        ):
            raise RoutingError("Both endpoints must be geocoded before routing")

        coord_str = (
            f"{origin.longitude},{origin.latitude};"
            f"{destination.longitude},{destination.latitude}"
        )
        url = (
            f"{self.base_url}/route/v1/{self.profile}/{coord_str}"
            "?overview=full&geometries=geojson&steps=false"
        )
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})

        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            if self.fallback is not None:
                self.fallback_used = True
                return self.fallback.route(origin, destination)
            raise RoutingError(f"OSRM failed: {exc}") from exc

        if payload.get("code") != "Ok" or not payload.get("routes"):
            if self.fallback is not None:
                self.fallback_used = True
                return self.fallback.route(origin, destination)
            raise RoutingError(f"OSRM error: {payload.get('code', 'unknown')}")

        route = payload["routes"][0]
        coords = route.get("geometry", {}).get("coordinates", [])
        # OSRM returns [lng, lat]; rest of the codebase uses [lat, lng].
        polyline = [[lat, lng] for lng, lat in coords]
        if not polyline and self.fallback is not None:
            self.fallback_used = True
            return self.fallback.route(origin, destination)

        distance_miles = float(route.get("distance", 0.0)) / self.METERS_PER_MILE
        duration_minutes = int(round(float(route.get("duration", 0.0)) / 60))

        return RouteLeg(
            origin=origin,
            destination=destination,
            distance_miles=distance_miles,
            duration_minutes=duration_minutes,
            polyline=polyline,
        )


_STATE_ABBR = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR",
    "California": "CA", "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE",
    "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID",
    "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS",
    "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD",
    "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
    "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE",
    "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ",
    "New Mexico": "NM", "New York": "NY", "North Carolina": "NC",
    "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR",
    "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC",
    "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX", "Utah": "UT",
    "Vermont": "VT", "Virginia": "VA", "Washington": "WA",
    "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
    "District of Columbia": "DC",
}


def _state_abbreviation(name: str) -> Optional[str]:
    return _STATE_ABBR.get(name, name)
