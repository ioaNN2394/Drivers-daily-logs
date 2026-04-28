"""Domain → JSON conversions for the API response."""

from __future__ import annotations

from typing import Any, Dict

from .domain.models import DailyLog, DutySegment, RemarkEntry, TripPlan


def trip_plan_to_dict(plan: TripPlan) -> Dict[str, Any]:
    return {
        "summary": {
            "total_distance_miles": round(plan.total_distance_miles, 1),
            "total_duration_minutes": plan.total_duration_minutes,
            "warnings": plan.warnings,
        },
        "request": {
            "current_location": _location_to_dict(plan.request.current),
            "pickup_location": _location_to_dict(plan.request.pickup),
            "dropoff_location": _location_to_dict(plan.request.dropoff),
            "current_cycle_used_hours": plan.request.current_cycle_used_hours,
            "start_time": plan.request.start_time.isoformat(),
            "driver_name": plan.request.driver_name,
            "carrier_name": plan.request.carrier_name,
            "carrier_address": plan.request.carrier_address,
            "vehicle_numbers": plan.request.vehicle_numbers,
            "commodity": plan.request.commodity,
            "load_number": plan.request.load_number,
            "driver_number": plan.request.driver_number,
            "co_driver_name": plan.request.co_driver_name,
            "cycle_type": plan.request.cycle_type,
            "adverse_driving": plan.request.adverse_driving,
            "use_sleeper_berth": plan.request.use_sleeper_berth,
        },
        "route": {
            "legs": [
                {
                    "from": _location_to_dict(leg.origin),
                    "to": _location_to_dict(leg.destination),
                    "distance_miles": round(leg.distance_miles, 1),
                    "duration_minutes": leg.duration_minutes,
                    "polyline": leg.polyline,
                }
                for leg in plan.legs
            ],
        },
        "stops": [
            {
                "kind": stop.kind.value,
                "location": stop.location.label,
                "minutes": stop.planned_minutes,
            }
            for stop in plan.stops
        ],
        "segments": [_segment_to_dict(s) for s in plan.segments],
        "daily_logs": [_daily_log_to_dict(d) for d in plan.daily_logs],
    }


def _location_to_dict(loc) -> Dict[str, Any]:
    return {
        "label": loc.label,
        "latitude": loc.latitude,
        "longitude": loc.longitude,
        "city": loc.city,
        "state": loc.state,
        "short_label": loc.short_label,
    }


def _segment_to_dict(seg: DutySegment) -> Dict[str, Any]:
    return {
        "start": seg.start.isoformat(),
        "end": seg.end.isoformat(),
        "minutes": seg.minutes,
        "status": seg.status.value,
        "event": seg.event.value,
        "location": seg.location_label,
        "miles": round(seg.miles, 1),
    }


def _daily_log_to_dict(log: DailyLog) -> Dict[str, Any]:
    return {
        "date": log.date,
        "miles_today": log.miles_today,
        "totals_minutes": log.totals_minutes,
        "segments": [_segment_to_dict(s) for s in log.segments],
        "remarks": [_remark_to_dict(r) for r in log.remarks],
    }


def _remark_to_dict(r: RemarkEntry) -> Dict[str, Any]:
    return {
        "time": r.time.isoformat(),
        "location": r.location_label,
        "status": r.status.value,
    }
