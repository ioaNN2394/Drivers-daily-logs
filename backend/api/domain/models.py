from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

from .enums import DutyStatus, EventType


@dataclass
class Location:
    label: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    city: Optional[str] = None
    state: Optional[str] = None

    @property
    def short_label(self) -> str:
        if self.city and self.state:
            return f"{self.city}, {self.state}"
        return self.label


@dataclass
class RouteLeg:
    origin: Location
    destination: Location
    distance_miles: float
    duration_minutes: int
    polyline: List[List[float]] = field(default_factory=list)


@dataclass
class TripRequest:
    current: Location
    pickup: Location
    dropoff: Location
    current_cycle_used_hours: float
    start_time: datetime
    driver_name: str = ""
    driver_number: str = ""  # 7-digit numeric code (validated by serializer)
    co_driver_name: str = ""
    carrier_name: str = ""
    carrier_address: str = ""
    vehicle_numbers: str = ""
    commodity: str = ""
    load_number: str = ""
    cycle_type: str = "70_8"  # "70_8" or "60_7"
    adverse_driving: bool = False
    use_sleeper_berth: bool = False


@dataclass
class DutySegment:
    """A single closed interval in the duty timeline.

    Times are timezone-aware UTC datetimes; durations are integer minutes.
    """

    start: datetime
    end: datetime
    status: DutyStatus
    event: EventType
    location_label: str
    miles: float = 0.0

    @property
    def minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)


@dataclass
class StopEvent:
    kind: EventType
    location: Location
    planned_minutes: int


@dataclass
class RemarkEntry:
    time: datetime
    location_label: str
    status: DutyStatus


@dataclass
class DailyLog:
    date: str  # ISO YYYY-MM-DD in home-terminal time
    segments: List[DutySegment] = field(default_factory=list)
    remarks: List[RemarkEntry] = field(default_factory=list)
    miles_today: float = 0.0
    totals_minutes: dict = field(default_factory=dict)


@dataclass
class TripPlan:
    request: TripRequest
    legs: List[RouteLeg]
    segments: List[DutySegment]
    stops: List[StopEvent]
    daily_logs: List[DailyLog]
    total_distance_miles: float
    total_duration_minutes: int
    warnings: List[str] = field(default_factory=list)
