#!/usr/bin/env python3
from collections import deque
from datetime import datetime
import math
import json
import sqlite3
from daily_schedule import DailySchedule
from statistics import median
import time

import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from waypoint import ChairWaypoint
from rclpy.clock import Clock, ClockType
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions
from std_msgs.msg import String, Float32, Bool


class BottleScale:
    """Confirm lift and return from consecutive load-cell samples."""
    TARE = 200.0
    FULL = 750.0
    TOLERANCE = 4.0
    MIN_SIP = 20.0

    def __init__(self):
        self.samples = deque(maxlen=3)
        self.last_time = None
        self.baseline = None
        self.lifted = False

    def read(self, grams, now):
        """Return (confirmed weight or None, new sip in ml)."""
        if self.last_time is not None and now - self.last_time > 0.5:
            self.samples.clear()
        self.last_time = now
        # Reject impossible loads and partial contact during placement.
        if not (0 <= grams < 100 or self.TARE - self.TOLERANCE <= grams <= self.FULL + self.TOLERANCE):
            self.samples.clear()
            return None, 0.0

        self.samples.append(grams)
        if len(self.samples) < 3 or max(self.samples) - min(self.samples) > self.TOLERANCE:
            return None, 0.0

        weight = median(self.samples)
        if weight < 100:
            self.lifted = True
            return 0.0, 0.0

        weight = min(self.FULL, max(self.TARE, weight))
        sip = 0.0
        if self.lifted and self.baseline is not None:
            difference = self.baseline - weight
            if difference >= self.MIN_SIP:
                sip = difference
        # A stable refill on the stand also becomes the next reference.
        self.baseline = weight
        self.lifted = False
        return weight, sip


class HydrationStudyNode(Node):
    def __init__(self):
        super().__init__('hydration_study_node')

        # The nudge topic controls only the dashboard face.
        self.ui_pub = self.create_publisher(String, '/hydrobot/display_alert', 10)
        self.nudge_pub = self.create_publisher(Bool, '/hydrobot/trigger_nudge', 10)
        self.log_pub = self.create_publisher(String, '/hydrobot/hydration_log', 10)

        # Subscriber (Simulated load cell / water level sensor in grams)
        self.weight_sub = self.create_subscription(
            Float32, '/bottle_weight_grams', self.weight_callback, 10
        )

        # Read once at startup. The launch file selects the simulation clock.
        self.study_duration_sec = self.declare_parameter('study_duration_sec', 1500).value
        self.hydration_interval_sec = self.declare_parameter('hydration_interval_sec', 1800).value
        self.wait_sec = self.declare_parameter('reminder_wait_sec', 30).value
        self.snooze_sec = self.declare_parameter('snooze_sec', 300).value
        enabled = self.declare_parameter('enable_approach', False).value
        self.break_duration = self.declare_parameter('break_duration_sec', 300).value
        if min(self.break_duration, self.study_duration_sec, self.hydration_interval_sec, self.wait_sec, self.snooze_sec) <= 0:
            raise ValueError('All timer intervals must be positive seconds')

        database = self.declare_parameter('history_db', '~/.local/share/hydrobot/history.sqlite3').value
        path = self.declare_parameter('schedule_file', '').value
        self.schedule = DailySchedule.load(database, path)
        self.dashboard_pub = self.create_publisher(String, '/hydrobot/dashboard', 1)
        self.summary_pub = self.create_publisher(String, '/hydrobot/daily_summary', 1)
        self.on_break = False
        self.quiet = False
        self.snoozed = False
        self.trip_allowed_at = 0.0
        self.scale = BottleScale()
        self.stable_pub = self.create_publisher(Float32, '/hydrobot/stable_weight_grams', 1)
        self.phase_pub = self.create_publisher(String, '/hydrobot/reminder_state', 1)
        self.create_subscription(Bool, '/hydrobot/snooze', self.snooze, 1)
        self.drive = self.create_publisher(Twist, '/cmd_vel', 1) if enabled else None
        room = self.declare_parameter('room', False).value
        self.navigator = ChairWaypoint() if room and enabled else None
        if self.navigator:
            self.create_subscription(Odometry, '/odom', self.odometry, 1)
        if enabled:
            self.create_subscription(String, '/hydrobot/motion_status', self.motion, 1)
        self.motion_state = None
        self.motion_at = self.bottle_at = float('-inf')
        self.phase = 'IDLE'
        now = self.seconds()
        self.study_due = now + self.study_duration_sec
        self.deadline = now + self.hydration_interval_sec
        self.next_report = time.monotonic() + 1.0  # Allow dashboard discovery on startup.
        # Simulation time schedules reminders. Steady time bounds each movement.
        self.timer = self.create_timer(0.05, self.tick, clock=Clock(clock_type=ClockType.STEADY_TIME))

    def seconds(self):
        return self.get_clock().now().nanoseconds * 1e-9

    def set_phase(self, phase):
        self.phase = phase
        self.phase_pub.publish(String(data=phase))

    def odometry(self, msg):
        self.navigator.update(msg, time.monotonic())

    def motion(self, msg):
        self.motion_state = msg.data
        self.motion_at = time.monotonic()
        if self.phase == 'APPROACH' and msg.data not in ('IDLE', 'FORWARD', 'TURNING'):
            self.stop('Approach canceled. Check the path and sensors.')

    def stop(self, alert):
        if self.phase == 'APPROACH':
            self.drive.publish(Twist())
        self.set_phase('STOP')
        self.ui_pub.publish(String(data=alert))

    def reset(self, delay):
        if self.phase == 'APPROACH':
            self.drive.publish(Twist())
        self.snoozed = False
        self.deadline = self.seconds() + delay
        self.set_phase('IDLE')
        self.nudge_pub.publish(Bool(data=False))

    def snooze(self, msg):
        if msg.data and self.phase != 'IDLE':
            self.reset(self.snooze_sec)
            self.snoozed = True
            self.ui_pub.publish(String(data=f'Water reminder snoozed for {self.snooze_sec} seconds.'))

    def weight_callback(self, msg: Float32):
        now = time.monotonic()
        weight, sip = self.scale.read(msg.data, now)
        # Withdraw permission immediately, without waiting for three zero readings.
        if weight is None or weight <= self.scale.TARE:
            self.bottle_at = float('-inf')
            if self.phase == 'APPROACH':
                self.stop('Approach canceled. Check the bottle.')
        else:
            self.bottle_at = now
        if weight is None:
            return
        self.stable_pub.publish(Float32(data=weight))
        if not sip:
            return
        self.reset(self.hydration_interval_sec)
        remaining = weight - self.scale.TARE
        log_msg = f'Sip logged: {sip:.0f} ml | Remaining: {remaining:.0f} ml'
        self.log_pub.publish(String(data=log_msg))
        try:
            self.schedule.record_sip(datetime.now().astimezone(), sip, remaining)
        except sqlite3.Error as exc:
            self.get_logger().error(f'Sip history write failed: {exc}')
            self.summary_pub.publish(String(data='History error · sip was not saved'))
        self.next_report = 0
        if not self.quiet:
            self.ui_pub.publish(String(data=f'Great job! {log_msg}'))
        self.get_logger().info(log_msg)

    def tick(self):
        now, wall = self.seconds(), time.monotonic()
        local = datetime.now().astimezone()
        self.quiet = self.schedule.is_quiet(local)
        if self.quiet and self.phase != 'IDLE':
            self.reset(self.hydration_interval_sec)

        messages = []
        water_message = None
        if now >= self.study_due:
            self.on_break = not self.on_break
            duration = self.break_duration if self.on_break else self.study_duration_sec
            self.study_due = now + duration
            messages.append('Study block complete. Take a break.' if self.on_break
                            else 'Break complete. Time to study.')

        if wall >= self.next_report:
            self.phase_pub.publish(String(data=self.phase))
            self.next_report = wall + 1.0
            try:
                count, ml = self.schedule.totals(local)
                for kind, message in self.schedule.due(local):
                    if kind == 'water':
                        if self.phase != 'IDLE' or self.snoozed:
                            continue
                        self.deadline = now
                        water_message = message
                        continue
                    if kind == 'break':
                        self.on_break = True
                        self.study_due = now + self.break_duration
                    messages.append(message)
                label = 'Break' if self.on_break else 'Focus'
                minutes, seconds = divmod(max(0, math.ceil(self.study_due - now)), 60)
                unit = 'sip' if count == 1 else 'sips'
                summary = f'Today · {ml:.0f} ml · {count} {unit}    {label} {minutes:02}:{seconds:02}'
                if self.quiet:
                    summary += '    Quiet hours'
                self.summary_pub.publish(String(data=summary))
                self.dashboard_pub.publish(String(data=json.dumps({
                    'week': self.schedule.week(local), 'sips': count,
                    'mode': label, 'remaining_sec': minutes * 60 + seconds,
                    'quiet': self.quiet,
                })))
            except sqlite3.Error as exc:
                self.get_logger().error(f'Daily schedule unavailable: {exc}')

        if self.quiet:
            if now >= self.deadline:
                self.deadline = now + self.hydration_interval_sec
                self.snoozed = False
            return

        if self.phase == 'IDLE' and now >= self.deadline:
            self.snoozed = False
            messages.append(water_message or 'Time to drink water.')
            messages.append('Take a sip or press Snooze.')
            self.nudge_pub.publish(Bool(data=True))
            self.deadline = now + self.wait_sec
            self.set_phase('WAIT')
        if messages:
            self.ui_pub.publish(String(data=' '.join(dict.fromkeys(messages))))

        if self.phase == 'WAIT' and now >= self.deadline:
            if self.drive is None or wall < self.trip_allowed_at:
                self.stop('Water reminder. Please take a sip or press Snooze.')
                return
            if self.motion_state != 'IDLE':
                self.stop('Approach skipped. Motion controller unavailable or busy.')
                return
        elif self.phase != 'APPROACH':
            return
        if wall - self.bottle_at > 0.5:
            self.stop('Approach canceled. Check the bottle or scale.')
        elif wall - self.motion_at > 0.25 or self.count_publishers('/cmd_vel') != 1:
            self.stop('Approach canceled. Check the controller and command sources.')
        elif self.phase == 'WAIT':
            self.trip_allowed_at = wall + self.schedule.cooldown
            self.approach_start = wall
            self.approach_sim_start = now
            self.set_phase('APPROACH')
        elif self.navigator:
            if wall - self.approach_start >= 60 or now - self.approach_sim_start >= 30:
                self.stop('Approach canceled. Chair waypoint timed out.')
        elif wall - self.approach_start >= 1.0 or now - self.approach_sim_start >= 1.0:
            self.stop('Water reminder. Please take a sip or press Snooze.')

        if self.phase == 'APPROACH':
            if self.navigator:
                request, result = self.navigator.command(now, wall)
                if result:
                    self.stop(result)
                    return
            else:
                request = Twist()
                request.linear.x = 0.03
            self.drive.publish(request)


def main(args=None):
    try:
        with rclpy.init(args=args, signal_handler_options=SignalHandlerOptions.SIGTERM):
            node = HydrationStudyNode()
            try:
                rclpy.spin(node)
            finally:
                node.schedule.db.close()
                node.destroy_node()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass


if __name__ == '__main__':
    main()
