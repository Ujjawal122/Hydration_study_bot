"""Daily history and alarm tests using an isolated SQLite database."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/hydro_bot_sim/scripts'))
from daily_schedule import DailySchedule


class TestDailySchedule(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'log.db'
        self.now = datetime(2026, 12, 23, 23, 59, tzinfo=timezone.utc)

    def open_schedule(self, **config):
        schedule = DailySchedule(self.path, config)
        self.addCleanup(schedule.db.close)
        return schedule

    def test_sips_persist_and_roll_over(self):
        first = self.open_schedule()
        first.record_sip(self.now, 50, 500)
        first.record_sip(self.now, 25, 475)
        first.db.close()
        second = self.open_schedule()
        self.assertEqual(second.totals(self.now), (2, 75))
        self.assertEqual(second.totals(self.now + timedelta(minutes=1)), (0, 0))

    def test_quiet_overnight(self):
        schedule = self.open_schedule(quiet_hours=['22:00', '07:00'],
                                      alarms=[{'kind': 'water', 'at': '23:59'}])
        self.assertFalse(schedule.due(self.now))
        self.assertTrue(schedule.is_quiet(self.now.replace(hour=6)))
        self.assertFalse(schedule.is_quiet(self.now.replace(hour=7, minute=0)))

    def test_same_minute_restart_and_cooldown_over_midnight(self):
        alarms = [{'kind': 'class', 'at': t} for t in ('23:59', '00:00', '00:03')]
        first = self.open_schedule(alarms=alarms, cooldown_sec=120)
        self.assertEqual(len(first.due(self.now)), 1)
        self.assertFalse(first.due(self.now))
        first.db.close()
        second = self.open_schedule(alarms=alarms, cooldown_sec=120)
        self.assertFalse(second.due(self.now))
        self.assertFalse(second.due(self.now + timedelta(minutes=1)))
        self.assertEqual(len(second.due(self.now + timedelta(minutes=4))), 1)

    def test_invalid_schedule(self):
        for config in [{'quiet_hours': ['20:00']}, {'cooldown_sec': -3},
                       {'alarms': [{'at': '24:00', 'kind': 'water'}]}]:
            with self.assertRaises(ValueError):
                self.open_schedule(**config)


if __name__ == '__main__':
    unittest.main()
