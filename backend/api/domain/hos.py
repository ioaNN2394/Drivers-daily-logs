"""Deterministic Hours-of-Service engine (MVP).

The engine tracks the driver's available driving capacity in three rolling
windows:

* Daily driving cap (11h)
* Daily on-duty window (14h) starting on the first work activity after a reset
* Cycle cap (70h / 8 days, simplified to a single rolling counter)

Plus the 30-minute break trigger (after 8h of cumulative driving without a
30-minute consecutive non-driving block).

All arithmetic is performed in **integer minutes**.
"""

from .config import HOSConfig


class HOSEngine:
    def __init__(self, config: HOSConfig, cycle_used_minutes: int = 0):
        self.config = config
        self.cycle_used_minutes = cycle_used_minutes

        # Reset to a fresh duty day. The engine assumes the driver enters
        # the simulation already rested (10h+ off-duty before start).
        self._reset_day()

    def _reset_day(self) -> None:
        self.driving_minutes_today = 0
        self.window_minutes_used = 0
        self.driving_since_break = 0
        self.window_started = False

    def cycle_remaining(self) -> int:
        return max(0, self.config.cycle_limit_minutes - self.cycle_used_minutes)

    def driving_remaining(self) -> int:
        return max(0, self.config.max_driving_minutes - self.driving_minutes_today)

    def window_remaining(self) -> int:
        if not self.window_started:
            return self.config.max_window_minutes
        return max(0, self.config.max_window_minutes - self.window_minutes_used)

    def minutes_until_break(self) -> int:
        return max(
            0,
            self.config.driving_before_break_minutes - self.driving_since_break,
        )

    def can_drive_minutes(self) -> int:
        """Maximum minutes the driver may legally drive right now without
        any new rest. Bounded by the most restrictive of the four limits.
        Returns 0 when the 30-minute break is due (minutes_until_break == 0)."""
        return min(
            self.driving_remaining(),
            self.window_remaining(),
            self.minutes_until_break(),
            self.cycle_remaining(),
        )

    def consume_driving(self, minutes: int) -> None:
        if minutes <= 0:
            return
        self._start_window()
        self.driving_minutes_today += minutes
        self.window_minutes_used += minutes
        self.driving_since_break += minutes
        self.cycle_used_minutes += minutes

    def consume_on_duty(self, minutes: int) -> None:
        """On-duty not driving (pickup, dropoff, fuel, paperwork)."""
        if minutes <= 0:
            return
        self._start_window()
        self.window_minutes_used += minutes
        self.cycle_used_minutes += minutes
        # A consecutive non-driving period of >= break_minutes also satisfies
        # the 30-minute break requirement.
        if minutes >= self.config.break_minutes:
            self.driving_since_break = 0

    def take_break(self, minutes: int) -> None:
        """Short non-driving block (off-duty/sleeper/on-duty not driving)
        used specifically to satisfy the 30-minute break."""
        if minutes <= 0:
            return
        # Off-duty break does NOT consume the 14h window per FMCSA, but for
        # MVP simplicity we still add it because the timeline is continuous;
        # callers should prefer take_off_duty_reset for true off-duty blocks.
        if minutes >= self.config.break_minutes:
            self.driving_since_break = 0

    def take_off_duty_reset(self) -> None:
        """10-hour consecutive off-duty period restores driving and window
        capacity. Cycle counter is unaffected (it is rolling 8-day)."""
        self._reset_day()

    def take_34h_restart(self) -> None:
        """34 consecutive hours off-duty (or sleeper) restart the rolling
        cycle counter to zero, per the FMCSA optional 34-hour restart."""
        self.cycle_used_minutes = 0
        self._reset_day()

    def _start_window(self) -> None:
        if not self.window_started:
            self.window_started = True
            self.window_minutes_used = 0
