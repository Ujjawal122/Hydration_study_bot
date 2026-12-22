"""Publish a repeatable two-sip scenario to a standalone hydration node."""
import time

import rclpy
from std_msgs.msg import Bool, Float32, String


def run(node):
    weight = node.create_publisher(Float32, '/bottle_weight_grams', 10)
    logs, resets, stable = [], [], []
    node.create_subscription(String, '/hydrobot/hydration_log', lambda m: logs.append(m.data), 10)
    node.create_subscription(Bool, '/hydrobot/trigger_nudge',
                             lambda m: resets.append(m.data) if not m.data else None, 10)
    node.create_subscription(Float32, '/hydrobot/stable_weight_grams',
                             lambda m: stable.append(m.data), 10)

    def spin(seconds):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.02)

    deadline = time.monotonic() + 8
    while not weight.get_subscription_count():
        if time.monotonic() > deadline:
            raise SystemExit('Start hydration_study_node.py in the same ROS domain.')
        spin(0.1)
    spin(0.5)
    if node.count_publishers('/bottle_weight_grams') != 1:
        raise SystemExit('Another scale is publishing. Close the dashboard before replay.')

    expected = 'Sip logged: 50 ml | Remaining: 500 ml'
    for label, samples, confirmed, count in [
        ('initial', [750]*5, 750, 0),
        ('glitch', [0, 730, 749, 750, 751], 750, 0),
        ('lift', [0]*5, 0, 0),
        ('return', [520, 695, 701, 700, 699, 700, 700], 700, 1),
        ('refill on stand', [750]*5, 750, 1),
        ('lift again', [0]*5, 0, 1),
        ('return again', [700]*8, 700, 2),
    ]:
        stable.clear()
        for value in samples:
            weight.publish(Float32(data=float(value)))
            spin(0.1)
        spin(0.15)
        print(label, stable[-1:], logs, resets)
        if stable[-1:] != [confirmed] or logs != [expected]*count or resets != [False]*count:
            raise SystemExit(f'Unexpected scale, log or nudge result during {label}')
    print('PASS: two 50 ml sips, two reminder resets, 100 ml consumed.')


if __name__ == '__main__':
    with rclpy.init():
        run(rclpy.create_node('mock_weight'))
