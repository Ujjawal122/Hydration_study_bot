#!/usr/bin/env python3
"""Simulation controller with room-only in-place turns. Every request passes through the same gate."""
import math
import time

import rclpy
from geometry_msgs.msg import Twist
from rclpy.clock import Clock, ClockType
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan
from std_msgs.msg import String


class MotionGate:
    SCAN_TIMEOUT = 0.35
    COMMAND_TIMEOUT = 0.25
    MAX_SPEED = 0.05
    FRAMES = {'front': ('front_sensor', 15), 'cliff': ('cliff_sensor_front', 5)}

    def __init__(self, room=False):
        self.room = room
        self.scans = {}
        self.speed = self.turn = 0.0
        self.last_request = 0.0

    def scan(self, name, msg, now, ros_time):
        frame, count = self.FRAMES[name]
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
        # Replayed frames must never refresh the watchdog, even with a paused clock.
        previous = self.scans.get(name)
        if previous and stamp == previous[1]:
            now = previous[0]
        valid = (msg.header.frame_id == frame and len(msg.ranges) == count
                 and 0 < msg.range_min < msg.range_max < math.inf
                 and stamp > 0 and -0.05 <= ros_time - stamp <= self.SCAN_TIMEOUT)
        if name == 'front':
            # Gazebo returns +inf for rays with no obstacle in range.
            clear = (msg.range_max > 0.25 and
                     all(r == math.inf or max(msg.range_min, 0.25) < r < msg.range_max
                         for r in msg.ranges))
        else:
            clear = all(msg.range_min < r < min(0.12, msg.range_max) for r in msg.ranges)
        self.scans[name] = (now, stamp, valid and clear)
        if not (valid and clear):
            self.speed = self.turn = 0.0

    def blocked(self, now, ros_time):
        for name in self.FRAMES:
            if name not in self.scans:
                return 'WAITING_' + name.upper()
            received, stamp, clear = self.scans[name]
            if now - received > self.SCAN_TIMEOUT or not -0.05 <= ros_time - stamp <= self.SCAN_TIMEOUT:
                return 'STALE_' + name.upper()
            if not clear:
                return 'BLOCKED_' + name.upper()
        return None

    def request(self, msg, now, ros_time):
        self.speed = self.turn = 0.0
        if self.blocked(now, ros_time):
            return
        if any((msg.linear.y, msg.linear.z, msg.angular.x, msg.angular.y)):
            return
        if msg.angular.z:
            if self.room and msg.linear.x == 0 and math.isfinite(msg.angular.z):
                self.turn = max(-0.5, min(0.5, msg.angular.z))
                self.last_request = now
            return
        if math.isfinite(msg.linear.x) and msg.linear.x > 0:
            self.speed = min(msg.linear.x, self.MAX_SPEED)
            self.last_request = now

    def output(self, now, ros_time):
        reason = self.blocked(now, ros_time)
        if reason or now - self.last_request >= self.COMMAND_TIMEOUT:
            self.speed = self.turn = 0.0
        if self.turn:
            return 0.0, 'TURNING'
        return self.speed, reason or ('FORWARD' if self.speed else 'IDLE')


class HydroBotDeskController(Node):
    def __init__(self):
        super().__init__('hydro_bot_desk_controller')
        self.gate = MotionGate(self.declare_parameter('room', False).value)
        self.drive = self.create_publisher(Twist, '/hydrobot/safe_cmd_vel', 1)
        self.status = self.create_publisher(String, '/hydrobot/motion_status', 1)
        for name, topic in [('front', '/front_scan'), ('cliff', '/cliff_front')]:
            self.create_subscription(LaserScan, topic,
                                     lambda msg, key=name: self.on_scan(key, msg),
                                     qos_profile_sensor_data)
        self.create_subscription(Twist, '/cmd_vel', self.on_request, 1)
        # Keep the watchdog running even if Gazebo stops publishing /clock.
        self.create_timer(0.05, self.publish_drive, clock=Clock(clock_type=ClockType.STEADY_TIME))

    def times(self):
        return time.monotonic(), self.get_clock().now().nanoseconds * 1e-9

    def on_scan(self, name, msg):
        self.gate.scan(name, msg, *self.times())

    def on_request(self, msg):
        self.gate.request(msg, *self.times())

    def publish_drive(self):
        cmd = Twist()
        cmd.linear.x, state = self.gate.output(*self.times())
        cmd.angular.z = self.gate.turn
        self.drive.publish(cmd)
        self.status.publish(String(data=state))


def main(args=None):
    try:
        with rclpy.init(args=args, signal_handler_options=SignalHandlerOptions.SIGTERM):
            node = HydroBotDeskController()
            try:
                rclpy.spin(node)
            finally:
                if rclpy.ok():
                    node.drive.publish(Twist())
                node.destroy_node()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass


if __name__ == '__main__':
    main()
