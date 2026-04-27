from datetime import datetime, timezone

from django.test import SimpleTestCase

from api.domain.config import HOSConfig
from api.domain.enums import DutyStatus, EventType
from api.domain.models import Location, RouteLeg, TripRequest
from api.domain.planner import TripPlanner


class FakeGeocoder:
    """Fake geocoder that returns canned coordinates by label."""

    table = {
        "A": (40.0, -90.0, "Acity", "IL"),
        "B": (40.5, -87.0, "Bcity", "IN"),
        "C": (33.7, -84.4, "Ccity", "GA"),
    }

    def geocode(self, query: str) -> Location:
        lat, lon, city, state = self.table[query]
        return Location(label=query, latitude=lat, longitude=lon,
                        city=city, state=state)


class FakeRouter:
    """Fake router that returns a fixed distance regardless of inputs.

    Distances are configured per ordered pair of labels.
    """

    def __init__(self, distances):
        self.distances = distances
        self.avg_speed = 55.0

    def route(self, origin: Location, destination: Location) -> RouteLeg:
        miles = self.distances[(origin.label, destination.label)]
        minutes = int(round(miles / self.avg_speed * 60))
        return RouteLeg(
            origin=origin,
            destination=destination,
            distance_miles=miles,
            duration_minutes=minutes,
            polyline=[
                [origin.latitude, origin.longitude],
                [destination.latitude, destination.longitude],
            ],
        )


def make_planner(distances):
    return TripPlanner(
        config=HOSConfig(),
        router=FakeRouter(distances),
        geocoder=FakeGeocoder(),
    )


def make_request(cycle_used=0.0):
    return TripRequest(
        current=Location(label="A"),
        pickup=Location(label="B"),
        dropoff=Location(label="C"),
        current_cycle_used_hours=cycle_used,
        start_time=datetime(2026, 4, 27, 8, 0, tzinfo=timezone.utc),
        driver_name="Jane Driver",
        carrier_name="Acme Transport",
    )


class PlannerTests(SimpleTestCase):
    def test_short_trip_fits_in_single_day(self):
        planner = make_planner({("A", "B"): 100, ("B", "C"): 100})
        plan = planner.plan(make_request())

        self.assertEqual(len(plan.daily_logs), 1)
        # Each daily log totals 24h.
        totals = plan.daily_logs[0].totals_minutes
        self.assertEqual(sum(totals.values()), 24 * 60)
        # Two on-duty stops: pickup and dropoff (no fuel for 200 mi).
        kinds = [s.kind for s in plan.stops]
        self.assertIn(EventType.PICKUP, kinds)
        self.assertIn(EventType.DROPOFF, kinds)
        self.assertNotIn(EventType.FUEL, kinds)

    def test_long_trip_inserts_fuel_and_rests(self):
        planner = make_planner({("A", "B"): 50, ("B", "C"): 1500})
        plan = planner.plan(make_request())

        kinds = [s.kind for s in plan.stops]
        # 1550 total miles -> at least one fuel stop (1000-mile threshold).
        self.assertGreaterEqual(kinds.count(EventType.FUEL), 1)
        # Trip needs more than 11h driving -> overnight rest required.
        rest_segments = [
            s for s in plan.segments if s.event == EventType.REST_10H
        ]
        self.assertGreaterEqual(len(rest_segments), 1)
        # Daily logs cover multiple days.
        self.assertGreaterEqual(len(plan.daily_logs), 2)
        for log in plan.daily_logs:
            self.assertEqual(sum(log.totals_minutes.values()), 24 * 60)

    def test_eleven_hour_driving_cap_is_respected(self):
        planner = make_planner({("A", "B"): 50, ("B", "C"): 1500})
        plan = planner.plan(make_request())

        # Sum driving minutes between consecutive REST_10H boundaries.
        run = 0
        max_run = 0
        for seg in plan.segments:
            if seg.event == EventType.REST_10H:
                max_run = max(max_run, run)
                run = 0
            elif seg.status == DutyStatus.DRIVING:
                run += seg.minutes
        max_run = max(max_run, run)
        self.assertLessEqual(max_run, 11 * 60)

    def test_cycle_exhaustion_triggers_34h_restart(self):
        planner = make_planner({("A", "B"): 50, ("B", "C"): 100})
        # 69.5h already used -> only 30 min of driving available before the
        # 70-hour cycle is exhausted. A 34-hour restart must be inserted
        # automatically and the trip must still finish.
        plan = planner.plan(make_request(cycle_used=69.5))

        restart_segments = [
            s for s in plan.segments if s.event == EventType.RESTART_34H
        ]
        self.assertGreaterEqual(len(restart_segments), 1)
        # 34-hour restart segments are exactly 34 * 60 minutes long.
        for seg in restart_segments:
            self.assertEqual(seg.minutes, 34 * 60)
        # Pre-restart driving must not exceed the remaining 30 min cycle.
        cycle_used = 69.5 * 60
        for seg in plan.segments:
            if seg.event == EventType.RESTART_34H:
                break
            if seg.status == DutyStatus.DRIVING:
                cycle_used += seg.minutes
        self.assertLessEqual(cycle_used, 70 * 60 + 1)

    def test_pickup_and_dropoff_are_on_duty_not_driving(self):
        planner = make_planner({("A", "B"): 100, ("B", "C"): 100})
        plan = planner.plan(make_request())

        for seg in plan.segments:
            if seg.event in (EventType.PICKUP, EventType.DROPOFF):
                self.assertEqual(seg.status, DutyStatus.ON_DUTY_NOT_DRIVING)
                self.assertEqual(seg.minutes, 60)

    def test_segments_have_no_gaps(self):
        planner = make_planner({("A", "B"): 200, ("B", "C"): 1300})
        plan = planner.plan(make_request())

        for prev, nxt in zip(plan.segments, plan.segments[1:]):
            self.assertEqual(prev.end, nxt.start)

    def test_sleeper_berth_uses_sleeper_status_for_rest(self):
        planner = make_planner({("A", "B"): 50, ("B", "C"): 1500})
        request = make_request()
        request.use_sleeper_berth = True
        plan = planner.plan(request)
        rest_segs = [s for s in plan.segments if s.event == EventType.REST_10H]
        self.assertGreaterEqual(len(rest_segs), 1)
        for seg in rest_segs:
            self.assertEqual(seg.status, DutyStatus.SLEEPER)

    def test_adverse_driving_extends_driving_cap(self):
        # 12 hours of driving (well above the 11h normal cap) should fit
        # within the adverse 13h cap before any 10h reset is required.
        planner = make_planner({("A", "B"): 50, ("B", "C"): 11 * 55})
        request = make_request()
        request.adverse_driving = True
        plan = planner.plan(request)

        run = 0
        max_run = 0
        for seg in plan.segments:
            if seg.event == EventType.REST_10H:
                max_run = max(max_run, run)
                run = 0
            elif seg.status == DutyStatus.DRIVING:
                run += seg.minutes
        max_run = max(max_run, run)
        # Adverse mode allows up to 13h driving in one window.
        self.assertLessEqual(max_run, 13 * 60)

    def test_60_7_cycle_lower_capacity(self):
        planner = make_planner({("A", "B"): 50, ("B", "C"): 100})
        request = make_request(cycle_used=59.5)  # only 30 min left under 60/7
        request.cycle_type = "60_7"
        plan = planner.plan(request)
        # Cycle is exhausted -> a 34-hour restart should appear.
        restart = [s for s in plan.segments if s.event == EventType.RESTART_34H]
        self.assertGreaterEqual(len(restart), 1)

    def test_drive_segment_labels_are_not_artificial(self):
        # A short trip stays within one closer-endpoint; the planner must
        # not produce labels like "Acity, IL -> Acity, IL".
        planner = make_planner({("A", "B"): 100, ("B", "C"): 100})
        plan = planner.plan(make_request())
        for seg in plan.segments:
            if seg.status == DutyStatus.DRIVING:
                if " → " in seg.location_label:
                    parts = seg.location_label.split(" → ")
                    self.assertNotEqual(
                        parts[0], parts[1],
                        f"Artificial label: {seg.location_label}",
                    )

    def test_every_daily_log_totals_24_hours(self):
        # Long trip across multiple days: every log must total 24h.
        planner = make_planner({("A", "B"): 200, ("B", "C"): 1500})
        plan = planner.plan(make_request())
        self.assertGreaterEqual(len(plan.daily_logs), 2)
        for log in plan.daily_logs:
            total = sum(log.totals_minutes.values())
            self.assertEqual(total, 24 * 60, f"Day {log.date} != 24h")

    def test_every_segment_has_a_location_label(self):
        # FMCSA requires city/state at every duty-status change.
        planner = make_planner({("A", "B"): 200, ("B", "C"): 1500})
        plan = planner.plan(make_request())
        for seg in plan.segments:
            self.assertTrue(
                seg.location_label and seg.location_label.strip(),
                f"Segment {seg.event} at {seg.start} missing location_label",
            )

    def test_short_trip_under_1000_miles_has_no_fuel_stop(self):
        # 50 + 800 = 850 mi < 1000 -> no fuel stop should be inserted.
        planner = make_planner({("A", "B"): 50, ("B", "C"): 800})
        plan = planner.plan(make_request())
        fuel = [s for s in plan.stops if s.kind == EventType.FUEL]
        self.assertEqual(
            len(fuel), 0,
            "No fuel stop should be inserted under 1,000 cumulative miles",
        )

    def test_cycle_used_at_limit_inserts_initial_34h_restart(self):
        # cycle_used == 70 hits the cycle limit exactly. The planner must
        # auto-insert a 34-hour restart at the start of the trip.
        planner = make_planner({("A", "B"): 50, ("B", "C"): 100})
        plan = planner.plan(make_request(cycle_used=70.0))
        self.assertGreaterEqual(
            len([s for s in plan.segments if s.event == EventType.RESTART_34H]),
            1,
        )
        self.assertTrue(any(
            "34-hour restart" in w.lower() or "34 hour" in w.lower()
            for w in plan.warnings
        ))
        # The first segment of the trip is the restart, anchored at the
        # current location (where the driver actually is).
        self.assertEqual(plan.segments[0].event, EventType.RESTART_34H)
        self.assertEqual(plan.segments[0].minutes, 34 * 60)

    def test_30min_break_satisfied_by_pickup_is_not_double_inserted(self):
        # The 60-min pickup is consecutive on-duty-not-driving and per FMCSA
        # also clears the 30-min break counter. The planner must not insert
        # an extra BREAK_30 segment that would double-count.
        planner = make_planner({("A", "B"): 7 * 55, ("B", "C"): 4 * 55})
        plan = planner.plan(make_request())
        breaks = [s for s in plan.segments if s.event == EventType.BREAK_30]
        # The 60-min pickup absorbs the break requirement; the 30-min
        # off-duty BREAK should not appear.
        self.assertEqual(
            len(breaks), 0,
            "BREAK_30 must not be inserted when a 60-min pickup already "
            "satisfies the 30-min break rule",
        )

    def test_adverse_and_sleeper_combine_correctly(self):
        # Adverse stretches caps to 13h/16h; sleeper renders rests as
        # SLEEPER. Both flags can be combined.
        planner = make_planner({("A", "B"): 50, ("B", "C"): 12 * 55})
        request = make_request()
        request.adverse_driving = True
        request.use_sleeper_berth = True
        plan = planner.plan(request)
        rests = [s for s in plan.segments if s.event == EventType.REST_10H]
        for r in rests:
            self.assertEqual(r.status, DutyStatus.SLEEPER)
        # Driving in any single window must respect the adverse 13h cap.
        run = 0
        max_run = 0
        for seg in plan.segments:
            if seg.event == EventType.REST_10H:
                max_run = max(max_run, run)
                run = 0
            elif seg.status == DutyStatus.DRIVING:
                run += seg.minutes
        max_run = max(max_run, run)
        self.assertLessEqual(max_run, 13 * 60)
