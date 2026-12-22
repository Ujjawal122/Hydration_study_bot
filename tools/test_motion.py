"""Deterministic Step 2 tests, no Gazebo or ROS discovery required."""
import math
from pathlib import Path
import sys
import unittest

from geometry_msgs.msg import Twist
from sensor_msgs.msg import LaserScan

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/hydro_bot_sim/scripts'))
from desk_patrol_node import MotionGate


class TestMotion(unittest.TestCase):
    def setUp(self):
        self.gate = MotionGate()
        self.cmd = Twist()
        self.cmd.linear.x = 0.2

    def scan(self, name, value=None, now=1., stamp=1):
        msg = LaserScan()
        msg.header.frame_id, count = self.gate.FRAMES[name]
        msg.header.stamp.sec = stamp
        if now > 1.:
            msg.header.stamp.nanosec = 10000000
        msg.range_min, msg.range_max = 0.01, 1.5
        msg.ranges = [math.inf if name == 'front' else 0.04] * count
        if value is not None:
            msg.ranges[0] = value
        self.gate.scan(name, msg, now, 1.)

    def move(self):
        self.scan('front')
        self.scan('cliff')
        self.gate.request(self.cmd, 1., 1.)
        self.assertEqual(self.gate.output(1., 1.), (0.05, 'FORWARD'))

    def test_no_startup_or_queued_motion(self):
        self.gate.request(self.cmd, 1., 1.)
        self.assertEqual(self.gate.output(1., 1.)[0], 0)
        self.scan('front')
        self.assertEqual(self.gate.output(1., 1.)[0], 0)
        self.scan('cliff')
        self.assertEqual(self.gate.output(1., 1.), (0., 'IDLE'))

    def test_obstacle_cliff_invalid_and_no_resume(self):
        for name, bad in [('front', 0.2), ('front', math.nan), ('front', -math.inf),
                          ('cliff', math.inf), ('cliff', 0.13), ('cliff', 0.)]:
            with self.subTest(name=name, bad=bad):
                self.move()
                self.scan(name, bad)
                self.gate.request(self.cmd, 1., 1.)
                self.assertEqual(self.gate.output(1., 1.), (0., 'BLOCKED_' + name.upper()))
                self.scan(name)
                self.assertEqual(self.gate.output(1., 1.), (0., 'IDLE'))

    def test_each_stream_drops_while_sim_time_frozen(self):
        for lost, live in [('front', 'cliff'), ('cliff', 'front')]:
            self.move()
            self.gate.request(self.cmd, 1.2, 1.)
            self.scan(live, now=1.36)
            self.assertEqual(self.gate.output(1.36, 1.), (0., 'STALE_' + lost.upper()))

    def test_replay_does_not_refresh_watchdog(self):
        self.move()
        self.gate.request(self.cmd, 1.2, 1.)
        self.scan('front', now=1.1)
        self.scan('front', now=1.3)
        self.scan('cliff', now=1.3)
        self.assertEqual(self.gate.output(1.46, 1.), (0., 'STALE_FRONT'))

    def test_old_stamp_and_request_timeout(self):
        self.move()
        self.assertEqual(self.gate.output(1.26, 1.), (0., 'IDLE'))
        self.move()
        self.assertEqual(self.gate.output(1.1, 1.5)[0], 0)
        self.scan('front', stamp=0)
        self.gate.request(self.cmd, 1., 1.)
        self.assertEqual(self.gate.output(1., 1.)[0], 0)

    def test_turn_only_in_room_and_stop_on_fault(self):
        self.move()
        self.cmd.linear.x = 0.
        self.cmd.angular.z = 1.
        self.gate.request(self.cmd, 1., 1.)
        self.assertEqual(self.gate.turn, 0.)
        self.gate.room = True
        self.gate.request(self.cmd, 1., 1.)
        self.assertEqual(self.gate.output(1., 1.), (0., 'TURNING'))
        self.assertEqual(self.gate.turn, 0.5)
        self.scan('front', 0.2)
        self.assertEqual(self.gate.turn, 0.)
        self.scan('front')
        self.gate.request(self.cmd, 1., 1.)
        self.assertEqual(self.gate.output(1.26, 1.), (0., 'IDLE'))
        self.assertEqual(self.gate.turn, 0.)

    def test_unsupported_commands(self):
        self.move()
        for speed in [-0.1, 0., math.nan, math.inf]:
            self.cmd.linear.x = speed
            self.gate.request(self.cmd, 1., 1.)
            self.assertEqual(self.gate.output(1., 1.)[0], 0)
        self.cmd.linear.x = 0.01
        self.cmd.angular.z = 0.2
        self.gate.request(self.cmd, 1., 1.)
        self.assertEqual(self.gate.output(1., 1.)[0], 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
