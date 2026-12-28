"""Exercise the reminder callbacks with controlled clocks, without ROS discovery."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/hydro_bot_sim/scripts'))
from daily_schedule import DailySchedule
from hydration_study_node import BottleScale, HydrationStudyNode
from geometry_msgs.msg import Twist
from std_msgs.msg import Bool, Float32, String


class ReminderTest(unittest.TestCase):
    def setUp(self):
        clock = patch('hydration_study_node.time.monotonic', return_value=10.)
        self.wall = clock.start()
        self.addCleanup(clock.stop)
        n = self.n = HydrationStudyNode.__new__(HydrationStudyNode)
        # Keep references to the test doubles for mock-specific assertions.
        self.sim_time = Mock(return_value=10.0)
        self.drive = Mock()
        self.nudge = Mock()
        self.alerts = Mock()
        n.drive = self.drive
        n.nudge_pub = self.nudge
        n.ui_pub = self.alerts
        n.log_pub = Mock()
        n.phase_pub = Mock()
        n.stable_pub = Mock()
        n.seconds = self.sim_time
        n.count_publishers = Mock(return_value=1)
        n.get_logger = Mock()
        n.schedule = DailySchedule(':memory:', {})
        self.addCleanup(n.schedule.db.close)
        n.summary_pub = Mock()
        n.dashboard_pub = Mock()
        n.on_break = n.quiet = n.snoozed = False
        n.break_duration = 300
        n.trip_allowed_at = 0.
        n.scale = BottleScale()
        n.navigator = None
        n.phase = 'IDLE'
        n.next_report = 0
        n.deadline = 10
        n.study_due = 12
        n.study_duration_sec = 4
        n.hydration_interval_sec = 10
        n.wait_sec = 2
        n.snooze_sec = 5
        n.motion(String(data='IDLE'))
        self.load(750)
        n.tick()
        self.assertEqual(n.phase, 'WAIT')
        self.drive.publish.assert_not_called()

    def load(self, value):
        for _ in range(3):
            self.n.weight_callback(Float32(data=float(value)))

    def tick(self, seconds):
        self.sim_time.return_value = seconds
        self.n.tick()

    def speeds(self):
        return [call.args[0].linear.x for call in self.drive.publish.call_args_list]

    def test_one_trip_despite_study_alerts(self):
        self.tick(11)
        self.tick(12)
        self.tick(13)
        self.tick(16)
        self.tick(40)
        self.assertEqual(self.speeds(), [0.03, 0.0])
        self.assertEqual(self.n.phase, 'STOP')
        self.assertEqual(self.nudge.publish.call_count, 1)
        alerts = [c.args[0].data for c in self.alerts.publish.call_args_list]
        self.assertEqual(sum('Please take a sip' in a for a in alerts), 1)

    def test_snooze_and_rearm(self):
        self.n.snooze(Bool(data=True))
        self.tick(12)
        self.assertEqual(self.n.phase, 'IDLE')
        self.tick(15)
        self.assertEqual(self.n.phase, 'WAIT')
        self.assertEqual(self.speeds(), [])

    def test_drink_during_wait(self):
        self.load(0)
        self.load(700)
        self.tick(13)
        self.assertEqual(self.n.phase, 'IDLE')
        self.assertEqual(self.n.deadline, 20)
        self.assertEqual(self.speeds(), [])

    def test_no_bottle(self):
        self.load(0)
        self.tick(12)
        self.assertEqual(self.speeds(), [])
        self.assertEqual(self.n.phase, 'STOP')

    def test_blocked_then_clear(self):
        self.tick(12)
        self.n.motion(String(data='BLOCKED_FRONT'))
        self.n.motion(String(data='IDLE'))
        self.tick(12.2)
        self.assertEqual(self.speeds(), [0.03, 0.])

    def test_stale_status(self):
        self.tick(12)
        self.wall.return_value += 0.3
        self.tick(12.1)
        self.assertEqual(self.speeds(), [0.03, 0.])

    def test_scale_timeout(self):
        self.tick(12)
        self.wall.return_value += 0.6
        self.n.motion(String(data='FORWARD'))
        self.tick(12.2)
        self.assertEqual(self.speeds(), [0.03, 0.])

    def test_lift_immediate_stop(self):
        self.tick(12)
        self.n.weight_callback(Float32(data=0.0))
        self.assertEqual(self.speeds(), [0.03, 0.])

    def test_snooze_in_motion(self):
        self.tick(12)
        self.n.snooze(Bool(data=True))
        self.assertEqual(self.speeds(), [0.03, 0.])
        self.assertEqual(self.n.phase, 'IDLE')

    def test_room_timeout_and_no_retry(self):
        navigator = Mock()
        navigator.command.return_value = (Twist(), None)
        self.n.navigator = navigator
        self.tick(12)
        self.n.motion(String(data='TURNING'))
        self.tick(14)
        self.assertEqual(self.n.phase, 'APPROACH')
        self.tick(42)
        self.tick(45)
        self.assertEqual(self.n.phase, 'STOP')
        self.assertEqual(navigator.command.call_count, 2)
        self.assertEqual(self.speeds()[-1], 0.)

    def test_quiet_hours_cancel_active_trip(self):
        self.tick(12)
        with patch.object(self.n.schedule, 'is_quiet', return_value=True):
            self.tick(13)
            self.tick(50)
        self.assertEqual(self.speeds(), [0.03, 0.])
        self.assertEqual(self.n.phase, 'IDLE')

    def test_cooldown_prevents_second_trip(self):
        self.tick(12)
        self.n.snooze(Bool(data=True))
        self.tick(17)
        self.tick(19)
        self.assertEqual(self.speeds(), [0.03, 0.])
        self.assertEqual(self.n.phase, 'STOP')

    def test_overlapping_alarms(self):
        self.n.reset(1)
        self.n.next_report = 0
        with patch.object(self.n.schedule, 'due', return_value=[
                ('water', 'Drink'), ('class', 'Class'), ('water', 'Drink')]):
            self.tick(11)
        self.assertIn('Class Drink', self.alerts.publish.call_args.args[0].data)
        self.tick(13)
        self.tick(14)
        self.assertEqual(self.speeds(), [0.03, 0.])

    def test_offline_alert_only(self):
        self.n.drive = None
        self.tick(12)
        self.assertEqual(self.n.phase, 'STOP')


if __name__ == '__main__':
    unittest.main(verbosity=2)
