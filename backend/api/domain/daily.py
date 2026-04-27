"""Splits a continuous duty timeline into 24-hour DailyLog pages with totals
and remarks, per FMCSA RODS requirements."""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from typing import List

from .enums import DutyStatus, EventType
from .models import DailyLog, DutySegment, RemarkEntry, TripRequest


def build_daily_logs(
    segments: List[DutySegment],
    request: TripRequest,
) -> List[DailyLog]:
    if not segments:
        return []

    tz = request.start_time.tzinfo or timezone.utc

    first_local = segments[0].start.astimezone(tz)
    last_local = segments[-1].end.astimezone(tz)
    cursor_date = first_local.date()
    end_date = last_local.date()

    # Split segments at midnight boundaries.
    split_segments: List[DutySegment] = []
    for seg in segments:
        split_segments.extend(_split_at_midnights(seg, tz))

    logs: List[DailyLog] = []
    while cursor_date <= end_date:
        day_start_local = datetime.combine(cursor_date, time.min, tzinfo=tz)
        day_end_local = day_start_local + timedelta(days=1)

        day_segs = [
            s for s in split_segments
            if s.start.astimezone(tz) >= day_start_local
            and s.end.astimezone(tz) <= day_end_local
        ]

        # If there are no segments today, fill with OFF_DUTY (rare but possible
        # at trailing edges).
        if not day_segs:
            day_segs = [
                DutySegment(
                    start=day_start_local,
                    end=day_end_local,
                    status=DutyStatus.OFF_DUTY,
                    event=EventType.OFF_DUTY,
                    location_label="",
                )
            ]
        else:
            day_segs = _pad_with_off_duty(
                day_segs, day_start_local, day_end_local
            )

        totals = _compute_totals(day_segs)
        miles_today = sum(s.miles for s in day_segs if s.status == DutyStatus.DRIVING)
        remarks = _build_remarks(day_segs, day_start_local, tz)

        logs.append(
            DailyLog(
                date=cursor_date.isoformat(),
                segments=day_segs,
                remarks=remarks,
                miles_today=round(miles_today, 1),
                totals_minutes=totals,
            )
        )
        cursor_date = cursor_date + timedelta(days=1)

    return logs


def _split_at_midnights(seg: DutySegment, tz) -> List[DutySegment]:
    out: List[DutySegment] = []
    cursor = seg.start
    cursor_local = cursor.astimezone(tz)
    end_local = seg.end.astimezone(tz)

    while True:
        next_midnight_local = (
            datetime.combine(cursor_local.date(), time.min, tzinfo=tz)
            + timedelta(days=1)
        )
        if end_local <= next_midnight_local:
            out.append(
                DutySegment(
                    start=cursor,
                    end=seg.end,
                    status=seg.status,
                    event=seg.event,
                    location_label=seg.location_label,
                    miles=_prorate_miles(seg, cursor, seg.end),
                )
            )
            break

        midnight_utc = next_midnight_local.astimezone(seg.start.tzinfo or tz)
        out.append(
            DutySegment(
                start=cursor,
                end=midnight_utc,
                status=seg.status,
                event=seg.event,
                location_label=seg.location_label,
                miles=_prorate_miles(seg, cursor, midnight_utc),
            )
        )
        cursor = midnight_utc
        cursor_local = next_midnight_local
    return out


def _prorate_miles(seg: DutySegment, slice_start, slice_end) -> float:
    if seg.miles <= 0 or seg.minutes <= 0:
        return 0.0
    slice_minutes = (slice_end - slice_start).total_seconds() / 60
    return seg.miles * slice_minutes / seg.minutes


def _pad_with_off_duty(
    day_segs: List[DutySegment], day_start, day_end
) -> List[DutySegment]:
    out: List[DutySegment] = []
    cursor = day_start
    for seg in day_segs:
        if seg.start > cursor:
            out.append(
                DutySegment(
                    start=cursor,
                    end=seg.start,
                    status=DutyStatus.OFF_DUTY,
                    event=EventType.OFF_DUTY,
                    location_label="",
                )
            )
        out.append(seg)
        cursor = seg.end
    if cursor < day_end:
        out.append(
            DutySegment(
                start=cursor,
                end=day_end,
                status=DutyStatus.OFF_DUTY,
                event=EventType.OFF_DUTY,
                location_label="",
            )
        )
    return out


def _compute_totals(day_segs: List[DutySegment]) -> dict:
    totals = {s.value: 0 for s in DutyStatus}
    for seg in day_segs:
        totals[seg.status.value] += seg.minutes
    return totals


def _build_remarks(day_segs: List[DutySegment], day_start, tz) -> List[RemarkEntry]:
    remarks: List[RemarkEntry] = []
    last_status = None
    for seg in day_segs:
        if seg.status == last_status:
            continue
        if not seg.location_label:
            continue
        remarks.append(
            RemarkEntry(
                time=seg.start,
                location_label=seg.location_label,
                status=seg.status,
            )
        )
        last_status = seg.status
    return remarks
