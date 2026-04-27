from datetime import datetime, timezone
from unittest.mock import patch

from django.test import SimpleTestCase
from rest_framework.test import APIClient

from api.domain.models import Location, RouteLeg


class FakeGeocoder:
    def geocode(self, query: str) -> Location:
        coords = {
            "Chicago, IL": (41.88, -87.63, "Chicago", "IL"),
            "Indianapolis, IN": (39.77, -86.16, "Indianapolis", "IN"),
            "Atlanta, GA": (33.75, -84.39, "Atlanta", "GA"),
        }
        lat, lon, city, state = coords.get(
            query, (40.0, -90.0, "Demo", "XX")
        )
        return Location(label=query, latitude=lat, longitude=lon,
                        city=city, state=state)


class HealthEndpointTests(SimpleTestCase):
    def test_health_returns_ok(self):
        client = APIClient()
        response = client.get("/api/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})


class PlanTripEndpointTests(SimpleTestCase):
    def setUp(self):
        self.client = APIClient()

    def test_validation_rejects_invalid_cycle_hours(self):
        response = self.client.post(
            "/api/trips/plan/",
            {
                "current_location": "Chicago, IL",
                "pickup_location": "Indianapolis, IN",
                "dropoff_location": "Atlanta, GA",
                "current_cycle_used_hours": -5,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("current_cycle_used_hours", response.json())

    @patch("api.views.NominatimGeocoder", FakeGeocoder)
    def test_plan_trip_returns_full_payload(self):
        response = self.client.post(
            "/api/trips/plan/",
            {
                "current_location": "Chicago, IL",
                "pickup_location": "Indianapolis, IN",
                "dropoff_location": "Atlanta, GA",
                "current_cycle_used_hours": 12.5,
                "start_time": datetime(
                    2026, 4, 27, 8, 0, tzinfo=timezone.utc
                ).isoformat(),
                "driver_name": "Jane Driver",
                "carrier_name": "Acme Transport",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        for key in ("summary", "request", "route", "stops", "segments", "daily_logs"):
            self.assertIn(key, body)
        self.assertGreater(body["summary"]["total_distance_miles"], 0)
        self.assertGreater(len(body["daily_logs"]), 0)
        for log in body["daily_logs"]:
            total = sum(log["totals_minutes"].values())
            self.assertEqual(total, 24 * 60)
