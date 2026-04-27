from enum import Enum


class DutyStatus(str, Enum):
    OFF_DUTY = "OFF_DUTY"
    SLEEPER = "SLEEPER"
    DRIVING = "DRIVING"
    ON_DUTY_NOT_DRIVING = "ON_DUTY_NOT_DRIVING"


class EventType(str, Enum):
    DRIVE = "DRIVE"
    PICKUP = "PICKUP"
    DROPOFF = "DROPOFF"
    FUEL = "FUEL"
    BREAK_30 = "BREAK_30"
    REST_10H = "REST_10H"
    RESTART_34H = "RESTART_34H"
    OFF_DUTY = "OFF_DUTY"
