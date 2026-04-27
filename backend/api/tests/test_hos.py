from django.test import SimpleTestCase

from api.domain.config import HOSConfig
from api.domain.hos import HOSEngine


class HOSEngineTests(SimpleTestCase):
    def setUp(self):
        self.config = HOSConfig()

    def test_fresh_driver_has_full_capacity(self):
        engine = HOSEngine(self.config)
        self.assertEqual(engine.driving_remaining(), 11 * 60)
        self.assertEqual(engine.window_remaining(), 14 * 60)
        self.assertEqual(engine.cycle_remaining(), 70 * 60)
        self.assertEqual(engine.minutes_until_break(), 8 * 60)

    def test_eight_hour_drive_triggers_break_requirement(self):
        engine = HOSEngine(self.config)
        engine.consume_driving(8 * 60)
        self.assertEqual(engine.minutes_until_break(), 0)
        # The break blocks further driving even though 11h cap is not reached.
        self.assertEqual(engine.can_drive_minutes(), 0)

    def test_break_resets_only_the_break_counter(self):
        engine = HOSEngine(self.config)
        engine.consume_driving(8 * 60)
        engine.take_break(30)
        self.assertEqual(engine.minutes_until_break(), 8 * 60)
        # Driving cap and window are unchanged by a 30-min break.
        self.assertEqual(engine.driving_remaining(), 3 * 60)

    def test_eleven_hour_cap_blocks_driving(self):
        engine = HOSEngine(self.config)
        # Need a break at 8h so we cannot do 11h in one shot.
        engine.consume_driving(8 * 60)
        engine.take_break(30)
        engine.consume_driving(3 * 60)
        self.assertEqual(engine.driving_remaining(), 0)
        self.assertEqual(engine.can_drive_minutes(), 0)

    def test_ten_hour_reset_restores_daily_capacity(self):
        engine = HOSEngine(self.config)
        engine.consume_driving(8 * 60)
        engine.take_break(30)
        engine.consume_driving(3 * 60)
        engine.take_off_duty_reset()
        self.assertEqual(engine.driving_remaining(), 11 * 60)
        self.assertEqual(engine.window_remaining(), 14 * 60)
        self.assertEqual(engine.minutes_until_break(), 8 * 60)

    def test_cycle_limit_is_rolling_and_persists_through_reset(self):
        engine = HOSEngine(self.config, cycle_used_minutes=68 * 60)
        self.assertEqual(engine.cycle_remaining(), 2 * 60)
        engine.take_off_duty_reset()
        # Daily reset must not refund cycle hours.
        self.assertEqual(engine.cycle_remaining(), 2 * 60)
        self.assertEqual(engine.can_drive_minutes(), 2 * 60)

    def test_on_duty_consecutive_thirty_min_satisfies_break(self):
        engine = HOSEngine(self.config)
        engine.consume_driving(8 * 60)
        # A 30-minute pickup or fuel stop counts as the break per FMCSA.
        engine.consume_on_duty(30)
        self.assertEqual(engine.minutes_until_break(), 8 * 60)
