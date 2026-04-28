from datetime import datetime, timezone

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .domain.config import HOSConfig
from .domain.models import Location, TripRequest
from .domain.planner import PlanningError, TripPlanner
from .domain.routing import (
    GeocodingError,
    HaversineRouter,
    NominatimGeocoder,
    OSRMRouter,
    RoutingError,
)
from .presenters import trip_plan_to_dict
from .serializers import TripPlanRequestSerializer


@api_view(["GET"])
def health(_request):
    return Response({"status": "ok"})


@api_view(["GET"])
def location_search(request):
    """Typeahead endpoint that proxies Nominatim and returns up to N matching
    locations for the given query string.
    """
    query = (request.query_params.get("q") or "").strip()
    try:
        limit = int(request.query_params.get("limit", 5))
    except (TypeError, ValueError):
        limit = 5

    if len(query) < 2:
        return Response({"results": []})

    geocoder = NominatimGeocoder()
    matches = geocoder.search(query, limit=limit)
    return Response({
        "results": [
            {
                "label": loc.label,
                "short_label": loc.short_label,
                "city": loc.city,
                "state": loc.state,
                "latitude": loc.latitude,
                "longitude": loc.longitude,
            }
            for loc in matches
        ]
    })


@api_view(["POST"])
def plan_trip(request):
    serializer = TripPlanRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data

    config = HOSConfig()
    geocoder = NominatimGeocoder()
    # OSRM gives real road geometry, distance and duration. If the public
    # endpoint is unreachable or rate-limited, transparently fall back to
    # the haversine straight-line approximation.
    haversine = HaversineRouter(average_speed_mph=config.average_speed_mph)
    router = OSRMRouter(fallback=haversine)
    planner = TripPlanner(config=config, router=router, geocoder=geocoder)

    trip_request = TripRequest(
        current=Location(label=data["current_location"]),
        pickup=Location(label=data["pickup_location"]),
        dropoff=Location(label=data["dropoff_location"]),
        current_cycle_used_hours=data["current_cycle_used_hours"],
        start_time=data.get("start_time") or datetime.now(timezone.utc),
        driver_name=data.get("driver_name", ""),
        driver_number=data.get("driver_number", ""),
        co_driver_name=data.get("co_driver_name", ""),
        carrier_name=data.get("carrier_name", ""),
        carrier_address=data.get("carrier_address", ""),
        vehicle_numbers=data.get("vehicle_numbers", ""),
        commodity=data.get("commodity", ""),
        load_number=data.get("load_number", ""),
        cycle_type=data.get("cycle_type", "70_8"),
        adverse_driving=data.get("adverse_driving", False),
        use_sleeper_berth=data.get("use_sleeper_berth", False),
    )

    try:
        plan = planner.plan(trip_request)
    except GeocodingError as exc:
        return Response(
            {"error": str(exc), "code": "GEOCODING_FAILED"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    except RoutingError as exc:
        return Response(
            {"error": str(exc), "code": "ROUTING_FAILED"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    except PlanningError as exc:
        return Response(
            {"error": str(exc), "code": "PLANNING_FAILED"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response(trip_plan_to_dict(plan))
