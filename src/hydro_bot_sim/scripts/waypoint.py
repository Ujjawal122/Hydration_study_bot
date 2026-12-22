"""Single named waypoint in the study_room odometry frame."""
import math

from geometry_msgs.msg import Twist


class ChairWaypoint:
    TARGET = (0.60, 0.18)
    TOLERANCE = 0.025

    def __init__(self):
        self.pose = None
        self.stamp = self.received = float('-inf')

    def update(self, msg, wall):
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
        p, q = msg.pose.pose.position, msg.pose.pose.orientation
        if (msg.header.frame_id != 'odom' or msg.child_frame_id != 'base_footprint'
                or not math.isfinite(p.x) or not math.isfinite(p.y)
                or not 0.99 <= math.hypot(q.x, q.y, q.z, q.w) <= 1.01
                or stamp <= 0):
            self.pose = None
            return
        if stamp <= self.stamp:
            return
        yaw = math.atan2(2 * (q.w*q.z + q.x*q.y), 1 - 2 * (q.y*q.y + q.z*q.z))
        self.pose = (p.x, p.y, yaw)
        self.stamp, self.received = stamp, wall

    def command(self, now, wall):
        if (self.pose is None or wall - self.received > 0.35
                or not -0.05 <= now - self.stamp <= 0.35):
            return None, 'Approach canceled. Odometry unavailable or stale.'
        x, y, yaw = self.pose
        dx, dy = self.TARGET[0] - x, self.TARGET[1] - y
        distance = math.hypot(dx, dy)
        if distance <= self.TOLERANCE:
            return None, 'Reached the chair stop. Please take a sip or press Snooze.'
        error = math.atan2(dy, dx) - yaw
        error = math.atan2(math.sin(error), math.cos(error))
        cmd = Twist()
        if abs(error) > 0.04:
            cmd.angular.z = max(-0.45, min(0.45, 2.0 * error))
        else:
            cmd.linear.x = min(0.05, 0.8 * distance)
        return cmd, None
