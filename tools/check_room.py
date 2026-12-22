"""Simulate a full bottle and check one ignored reminder in a fresh floor world."""
import argparse
import math
import time

import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from std_msgs.msg import Float32, String


def run(node, blocked):
    weight = node.create_publisher(Float32, '/bottle_weight_grams', 1)
    poses, outputs, alerts, phases, states = [], [], [], [], []
    node.create_subscription(Odometry, '/odom', lambda m: poses.append(m.pose.pose.position), 1)
    node.create_subscription(Twist, '/hydrobot/safe_cmd_vel', outputs.append, 10)
    node.create_subscription(String, '/hydrobot/display_alert', lambda m: alerts.append(m.data), 10)
    node.create_subscription(String, '/hydrobot/reminder_state', lambda m: phases.append(m.data), 10)
    node.create_subscription(String, '/hydrobot/motion_status', lambda m: states.append(m.data), 10)
    start = time.monotonic()
    next_load = start
    stopped = None
    while time.monotonic() - start < 85:
        now = time.monotonic()
        if now >= next_load:
            if node.count_publishers('/bottle_weight_grams') > 1:
                raise SystemExit('Disable the dashboard and use only one simulated scale.')
            weight.publish(Float32(data=750.0))
            next_load = now + 0.1
        rclpy.spin_once(node, timeout_sec=0.02)
        if phases[-1:] == ['STOP']:
            stopped = stopped or now
            if now - stopped > 1:
                break
    print('Alerts', alerts, 'Motion states', set(states))
    if not stopped or not poses or len(outputs) < 10:
        raise SystemExit('Missing STOP, odometry or drive commands')
    pos = poses[-1]
    error = math.hypot(pos.x - 0.6, pos.y - 0.18)
    print(f'Final odometry ({pos.x:.3f}, {pos.y:.3f}), distance to marker {error:.3f} m')
    if any(m.linear.x or m.angular.z for m in outputs[-10:]):
        raise SystemExit('Drive output did not stay zero')
    if blocked:
        if 'BLOCKED_FRONT' not in states or error <= 0.025:
            raise SystemExit('Expected obstruction before arrival')
    elif (error > 0.025 or not {'TURNING', 'FORWARD'} <= set(states)
          or sum('Reached the chair' in s for s in alerts) != 1):
        raise SystemExit('Expected one successful chair approach')
    print('PASS')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--blocked', action='store_true')
    args = parser.parse_args()
    with rclpy.init(args=[]):
        run(rclpy.create_node('check_room'), args.blocked)
