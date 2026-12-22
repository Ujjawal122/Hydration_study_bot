"""Navigation checks in the floor world odometry frame."""
import math
from pathlib import Path
import sys
import unittest

from nav_msgs.msg import Odometry

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/hydro_bot_sim/scripts'))
from waypoint import ChairWaypoint


class TestWaypoint(unittest.TestCase):
    def setUp(self):
        self.nav = ChairWaypoint()
        self.msg = Odometry()
        self.msg.header.frame_id = 'odom'
        self.msg.child_frame_id = 'base_footprint'
        self.msg.header.stamp.sec = 1
        self.msg.pose.pose.orientation.w = 1.

    def command(self):
        self.nav.update(self.msg, 10.)
        return self.nav.command(1., 10.)

    def test_turn_first(self):
        cmd, _ = self.command()
        self.assertEqual(cmd.linear.x, 0)
        self.assertGreater(cmd.angular.z, 0)
        self.assertLessEqual(cmd.angular.z, 0.45)

    def test_drive_when_aligned(self):
        half = math.atan2(0.18, 0.6) / 2
        self.msg.pose.pose.orientation.z = math.sin(half)
        self.msg.pose.pose.orientation.w = math.cos(half)
        cmd, _ = self.command()
        self.assertEqual(cmd.angular.z, 0)
        self.assertEqual(cmd.linear.x, 0.05)

    def test_shortest_turn_across_pi(self):
        self.msg.pose.pose.position.x = 1.
        self.msg.pose.pose.position.y = 0.21
        self.msg.pose.pose.orientation.z = 1.
        self.msg.pose.pose.orientation.w = 0.
        cmd, _ = self.command()
        self.assertGreater(cmd.angular.z, 0)
        self.assertLess(cmd.angular.z, 0.2)

    def test_inside_target(self):
        self.msg.pose.pose.position.x = 0.59
        self.msg.pose.pose.position.y = 0.18
        cmd, result = self.command()
        self.assertIsNone(cmd)
        self.assertIn('Reached', result)

    def test_missing_stale_and_replayed(self):
        self.assertIsNone(self.nav.command(1., 10.)[0])
        self.command()
        self.nav.update(self.msg, 10.5)
        self.assertIsNone(self.nav.command(1., 10.5)[0])
        self.assertIsNone(self.nav.command(1.5, 10.)[0])

    def test_bad_pose(self):
        self.msg.pose.pose.position.y = math.nan
        self.assertIsNone(self.command()[0])
        self.msg.pose.pose.position.y = 0.
        self.msg.pose.pose.orientation.w = 0.
        self.assertIsNone(self.command()[0])


if __name__ == '__main__':
    unittest.main()
