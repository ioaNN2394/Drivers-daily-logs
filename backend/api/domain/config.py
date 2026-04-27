from dataclasses import dataclass, replace


@dataclass(frozen=True)
class HOSConfig:
    """Hours-of-Service configuration for property-carrying drivers.

    Defaults match the 70-hour / 8-day cycle. Use `for_cycle("60_7")` to
    obtain a configuration for carriers that do not operate every day.
    """

    # Daily limits (minutes)
    max_driving_minutes: int = 11 * 60
    max_window_minutes: int = 14 * 60
    daily_reset_minutes: int = 10 * 60

    # 30-minute break after 8h cumulative driving
    driving_before_break_minutes: int = 8 * 60
    break_minutes: int = 30

    # Cycle limit: rolling
    cycle_limit_minutes: int = 70 * 60
    cycle_window_days: int = 8

    # 34-hour restart (FMCSA optional reset of the rolling cycle counter)
    restart_minutes: int = 34 * 60

    # Adverse driving conditions extension (up to +2h driving, +2h window)
    adverse_extra_driving_minutes: int = 2 * 60
    adverse_extra_window_minutes: int = 2 * 60

    # Operational durations
    pickup_minutes: int = 60
    dropoff_minutes: int = 60
    fuel_stop_minutes: int = 30
    fuel_stop_every_miles: float = 1000.0

    # Speed fallback when route provider gives only distance
    average_speed_mph: float = 55.0

    @classmethod
    def for_cycle(cls, cycle_type: str) -> "HOSConfig":
        if cycle_type == "60_7":
            return cls(cycle_limit_minutes=60 * 60, cycle_window_days=7)
        return cls()  # default 70/8

    def with_adverse(self, enabled: bool) -> "HOSConfig":
        if not enabled:
            return self
        return replace(
            self,
            max_driving_minutes=self.max_driving_minutes + self.adverse_extra_driving_minutes,
            max_window_minutes=self.max_window_minutes + self.adverse_extra_window_minutes,
        )
