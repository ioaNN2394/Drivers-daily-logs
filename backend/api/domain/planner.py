"""Trip planner: turns a TripRequest plus map data into a complete duty
timeline with required operational stops, respecting HOS limits."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from typing import List, Tuple

from .config import HOSConfig
from .enums import DutyStatus, EventType
from .hos import HOSEngine
from .models import (
    DutySegment,
    Location,
    RouteLeg,
    StopEvent,
    TripPlan,
    TripRequest,
)
from .routing import Geocoder, Router


class PlanningError(Exception):
    pass


class TripPlanner:
    def __init__(
        self,
        config: HOSConfig,
        router: Router,
        geocoder: Geocoder,
    ):
        self.config = config
        self.router = router
        self.geocoder = geocoder

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------
    def plan(self, request: TripRequest) -> TripPlan:
        request = self._geocode_request(request)
        legs = self._build_legs(request)

        # Resolve effective HOSConfig from the request flags.
        effective_config = HOSConfig.for_cycle(request.cycle_type).with_adverse(
            request.adverse_driving
        )

        cycle_used_min = int(round(request.current_cycle_used_hours * 60))
        if cycle_used_min < 0:
            raise PlanningError("current_cycle_used_hours cannot be negative")
        if cycle_used_min > effective_config.cycle_limit_minutes:
            raise PlanningError(
                "current_cycle_used_hours exceeds the cycle limit "
                f"({effective_config.cycle_limit_minutes // 60}h)."
            )

        warnings: List[str] = []
        prepend_segments: List[DutySegment] = []
        clock = request.start_time

        # If the cycle is fully consumed at the start, automatically insert a
        # 34-hour restart before any work begins instead of refusing the trip.
        if cycle_used_min >= effective_config.cycle_limit_minutes:
            restart_seg = DutySegment(
                start=clock,
                end=clock + timedelta(minutes=effective_config.restart_minutes),
                status=(
                    DutyStatus.SLEEPER if request.use_sleeper_berth
                    else DutyStatus.OFF_DUTY
                ),
                event=EventType.RESTART_34H,
                location_label=request.current.short_label,
            )
            prepend_segments.append(restart_seg)
            clock = restart_seg.end
            cycle_used_min = 0
            warnings.append(
                "Cycle exhausted at start; a 34-hour restart was inserted."
            )

        # Detect whether the routing layer fell back to haversine on any leg
        # (OSRM unreachable / rate-limited). The planner surfaces this as a
        # user-visible warning.
        if getattr(self.router, "fallback_used", False):
            warnings.append(
                "OSRM routing was unavailable; route geometry, distance and "
                "duration use a haversine approximation. Real-road accuracy "
                "may be reduced."
            )

        engine = HOSEngine(effective_config, cycle_used_minutes=cycle_used_min)
        # Use the (possibly post-restart) clock as the working start time.
        request_for_walk = replace(request, start_time=clock)
        segments, stops, walk_warnings = self._walk_timeline(
            request_for_walk, legs, engine
        )
        segments = prepend_segments + segments
        warnings.extend(walk_warnings)

        from .daily import build_daily_logs

        daily_logs = build_daily_logs(segments, request)

        total_distance = sum(leg.distance_miles for leg in legs)
        total_duration = sum(seg.minutes for seg in segments)

        return TripPlan(
            request=request,
            legs=legs,
            segments=segments,
            stops=stops,
            daily_logs=daily_logs,
            total_distance_miles=total_distance,
            total_duration_minutes=total_duration,
            warnings=warnings,
        )

    # ------------------------------------------------------------------
    # Phase 4 helpers
    # ------------------------------------------------------------------
    def _geocode_request(self, request: TripRequest) -> TripRequest:
        request.current = self._ensure_geocoded(request.current)
        request.pickup = self._ensure_geocoded(request.pickup)
        request.dropoff = self._ensure_geocoded(request.dropoff)
        return request

    def _ensure_geocoded(self, location: Location) -> Location:
        if location.latitude is not None and location.longitude is not None:
            return location
        resolved = self.geocoder.geocode(location.label)
        # Keep user-supplied label if it was richer than the geocoder result.
        if not resolved.label:
            resolved.label = location.label
        return resolved

    def _build_legs(self, request: TripRequest) -> List[RouteLeg]:
        leg1 = self.router.route(request.current, request.pickup)
        leg2 = self.router.route(request.pickup, request.dropoff)
        return [leg1, leg2]

    def _walk_timeline(
        self,
        request: TripRequest,
        legs: List[RouteLeg],
        engine: HOSEngine,
    ) -> Tuple[List[DutySegment], List[StopEvent], List[str]]:
        avg_speed = self.config.average_speed_mph
        leg1_miles = legs[0].distance_miles
        total_miles = sum(leg.distance_miles for leg in legs)

        milestones = self._compute_milestones(leg1_miles, total_miles)
        segments: List[DutySegment] = []
        stops: List[StopEvent] = []
        warnings: List[str] = []

        position_miles = 0.0
        clock = request.start_time
        current_label = request.current.short_label

        # Safety guard against infinite loops.
        loop_guard = 0
        max_iterations = 5000

        while position_miles < total_miles - 0.01:
            loop_guard += 1
            if loop_guard > max_iterations:
                warnings.append("Planner aborted: max iterations exceeded.")
                break

            next_idx, next_milestone = self._next_milestone(
                milestones, position_miles
            )
            miles_to_next = next_milestone[0] - position_miles
            minutes_to_next = max(
                1, int(round(miles_to_next / avg_speed * 60))
            )

            drivable = engine.can_drive_minutes()
            if drivable <= 0:
                clock, seg = self._insert_rest(
                    engine, clock, current_label, request
                )
                segments.append(seg)
                if seg.event == EventType.RESTART_34H:
                    warnings.append(
                        "Cycle exhausted mid-trip; a 34-hour restart was inserted."
                    )
                continue

            drive_for = min(drivable, minutes_to_next)
            miles_driven = drive_for / 60.0 * avg_speed
            seg_end = clock + timedelta(minutes=drive_for)
            label_target = self._location_label_at(
                position_miles + miles_driven, leg1_miles, legs, request
            )
            drive_label = self._driving_label(
                current_label, label_target, len(segments) == 0,
                request.current.short_label,
            )
            segments.append(
                DutySegment(
                    start=clock,
                    end=seg_end,
                    status=DutyStatus.DRIVING,
                    event=EventType.DRIVE,
                    location_label=drive_label,
                    miles=miles_driven,
                )
            )
            engine.consume_driving(drive_for)
            position_miles += miles_driven
            clock = seg_end
            current_label = label_target

            if position_miles >= next_milestone[0] - 0.01:
                position_miles = next_milestone[0]
                kind = next_milestone[1]
                clock, seg, stop = self._insert_milestone_stop(
                    kind, engine, clock, request, position_miles, leg1_miles, legs
                )
                segments.append(seg)
                stops.append(stop)
                current_label = seg.location_label
                milestones.pop(next_idx)

        return segments, stops, warnings

    # ------------------------------------------------------------------
    # Milestones
    # ------------------------------------------------------------------
    def _compute_milestones(
        self, leg1_miles: float, total_miles: float
    ) -> List[Tuple[float, EventType]]:
        milestones: List[Tuple[float, EventType]] = []
        # Fuel stops every N miles (strictly between 0 and total).
        step = self.config.fuel_stop_every_miles
        m = step
        while m < total_miles - 0.01:
            milestones.append((m, EventType.FUEL))
            m += step
        milestones.append((leg1_miles, EventType.PICKUP))
        milestones.append((total_miles, EventType.DROPOFF))
        milestones.sort(key=lambda x: x[0])
        return milestones

    @staticmethod
    def _next_milestone(
        milestones: List[Tuple[float, EventType]], position_miles: float
    ) -> Tuple[int, Tuple[float, EventType]]:
        for idx, m in enumerate(milestones):
            if m[0] > position_miles + 0.01:
                return idx, m
        # Should never happen because dropoff is always the last milestone.
        return len(milestones) - 1, milestones[-1]

    # ------------------------------------------------------------------
    # Inserting rests / stops
    # ------------------------------------------------------------------
    def _insert_rest(
        self,
        engine: HOSEngine,
        clock,
        location_label: str,
        request: TripRequest,
    ):
        # Pick the smallest legal rest that unblocks driving:
        #   * 30-min break       — only the break is due
        #   * 34h restart        — cycle is exhausted
        #   * 10h daily reset    — driving cap or window cap reached
        cycle_exhausted = engine.cycle_remaining() <= 0
        only_break_needed = (
            engine.minutes_until_break() == 0
            and engine.driving_remaining() > 0
            and engine.window_remaining() > 0
            and not cycle_exhausted
        )

        if only_break_needed:
            duration = engine.config.break_minutes
            event = EventType.BREAK_30
            status = DutyStatus.OFF_DUTY
        elif cycle_exhausted:
            duration = engine.config.restart_minutes
            event = EventType.RESTART_34H
            status = (
                DutyStatus.SLEEPER if request.use_sleeper_berth
                else DutyStatus.OFF_DUTY
            )
        else:
            duration = engine.config.daily_reset_minutes
            event = EventType.REST_10H
            status = (
                DutyStatus.SLEEPER if request.use_sleeper_berth
                else DutyStatus.OFF_DUTY
            )

        seg_end = clock + timedelta(minutes=duration)
        seg = DutySegment(
            start=clock,
            end=seg_end,
            status=status,
            event=event,
            location_label=location_label,
        )
        if event == EventType.BREAK_30:
            engine.take_break(duration)
        elif event == EventType.RESTART_34H:
            engine.take_34h_restart()
        else:
            engine.take_off_duty_reset()
        return seg_end, seg

    def _insert_milestone_stop(
        self,
        kind: EventType,
        engine: HOSEngine,
        clock,
        request: TripRequest,
        position_miles: float,
        leg1_miles: float,
        legs: List[RouteLeg],
    ):
        if kind == EventType.PICKUP:
            duration = self.config.pickup_minutes
            label = request.pickup.short_label
        elif kind == EventType.DROPOFF:
            duration = self.config.dropoff_minutes
            label = request.dropoff.short_label
        else:  # FUEL
            duration = self.config.fuel_stop_minutes
            label = self._fuel_label(position_miles, leg1_miles, legs)

        seg_end = clock + timedelta(minutes=duration)
        seg = DutySegment(
            start=clock,
            end=seg_end,
            status=DutyStatus.ON_DUTY_NOT_DRIVING,
            event=kind,
            location_label=label,
        )
        engine.consume_on_duty(duration)
        stop = StopEvent(kind=kind, location=Location(label=label), planned_minutes=duration)
        return seg_end, seg, stop

    # ------------------------------------------------------------------
    # Location interpolation for in-leg labels
    # ------------------------------------------------------------------
    @staticmethod
    def _driving_label(
        current_label: str,
        target_label: str,
        is_first_drive: bool,
        origin_label: str,
    ) -> str:
        """Build a non-artificial location label for a DRIVE segment.

        * `Departed {origin}`         — for the very first drive segment.
        * `Driving near {city}`       — when the closest endpoint is the
                                        same as the previous segment's
                                        location (no real city change).
        * `{from} → {to}`             — for true inter-city driving.
        """
        if is_first_drive:
            return f"Departed {origin_label}"
        if current_label == target_label:
            return f"Driving near {target_label}"
        # Strip a leading "near " or "Driving near " from current_label so
        # transitions read cleanly (e.g. "Chicago, IL → Indianapolis, IN").
        from_clean = current_label
        for prefix in ("Driving near ", "near ", "Departed "):
            if from_clean.startswith(prefix):
                from_clean = from_clean[len(prefix):]
                break
        return f"{from_clean} → {target_label}"

    @staticmethod
    def _location_label_at(
        position_miles: float,
        leg1_miles: float,
        legs: List[RouteLeg],
        request: TripRequest,
    ) -> str:
        # FMCSA RODS requires city/state at every duty-status change. While
        # in transit we use the closer leg endpoint as the best available
        # proxy (no intermediate geocoding in the MVP).
        if position_miles < leg1_miles - 0.01:
            return _nearest_endpoint(
                position_miles, leg1_miles, legs[0].origin, legs[0].destination
            )
        local = position_miles - leg1_miles
        return _nearest_endpoint(
            local, legs[1].distance_miles, legs[1].origin, legs[1].destination
        )

    @staticmethod
    def _fuel_label(
        position_miles: float,
        leg1_miles: float,
        legs: List[RouteLeg],
    ) -> str:
        if position_miles <= leg1_miles:
            nearest = _nearest_endpoint(
                position_miles, leg1_miles, legs[0].origin, legs[0].destination
            )
        else:
            local = position_miles - leg1_miles
            nearest = _nearest_endpoint(
                local, legs[1].distance_miles, legs[1].origin, legs[1].destination
            )
        return f"near {nearest}"


def _nearest_endpoint(position: float, leg_length: float, from_loc, to_loc) -> str:
    span = max(0.01, leg_length)
    ratio = position / span
    return (from_loc if ratio < 0.5 else to_loc).short_label
