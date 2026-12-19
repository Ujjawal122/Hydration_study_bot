"""Observe a running stationary HydroBot for five simulated seconds."""
import math
import time

import rclpy
from nav_msgs.msg import Odometry
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import LaserScan
from tf2_msgs.msg import TFMessage


def seconds(stamp):
    return stamp.sec + stamp.nanosec * 1e-9


def check(node):
    topics = {'/clock': Clock, '/front_scan': LaserScan, '/cliff_front': LaserScan,
              '/odom': Odometry, '/tf': TFMessage}
    samples = {name: [] for name in topics}
    for name, kind in topics.items():
        node.create_subscription(kind, name, samples[name].append, qos_profile_sensor_data)

    deadline = time.monotonic() + 60
    start = None
    while time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=0.2)
        if all(samples.values()):
            now = seconds(samples['/clock'][-1].clock)
            if start is None:
                start = now
            if now - start >= 5:
                break
    else:
        raise SystemExit(f'Timeout. Message counts: {[(k, len(v)) for k, v in samples.items()]}')

    for name, messages in samples.items():
        print(name, len(messages), 'messages')
    for name, frame, rays in [('/front_scan', 'front_sensor', 15),
                              ('/cliff_front', 'cliff_sensor_front', 5)]:
        scans = samples[name]
        duration = seconds(scans[-1].header.stamp) - seconds(scans[0].header.stamp)
        print(name, scans[-1].header.frame_id, list(scans[-1].ranges))
        if duration < 4 or any(s.header.frame_id != frame or len(s.ranges) != rays
                               or any(math.isnan(r) or r <= 0 for r in s.ranges) for s in scans):
            raise SystemExit(f'Check {name} timestamps, frame and ranges')
        print(f'{(len(scans)-1)/duration:.1f} Hz in simulation time')
    if not all(0.01 < r < 0.12 for r in samples['/cliff_front'][-1].ranges):
        raise SystemExit('Expected the desk below the cliff sensor')
    if not any(t.header.frame_id == 'odom' and t.child_frame_id == 'base_footprint'
               for msg in samples['/tf'] for t in msg.transforms):
        raise SystemExit('Missing odom to base_footprint transform')
    odom = samples['/odom']
    if seconds(odom[-1].header.stamp) - seconds(odom[0].header.stamp) < 4:
        raise SystemExit('Odometry stopped')
    origin = odom[0].pose.pose.position
    drift = max(math.hypot(m.pose.pose.position.x - origin.x,
                           m.pose.pose.position.y - origin.y) for m in odom)
    print(f'Maximum odometry displacement {drift:.6f} m')
    if node.count_publishers('/cmd_vel') or drift > 0.001 or any(
            abs(m.twist.twist.angular.z) > 0.01 for m in odom):
        raise SystemExit('Check velocity publishers or unexpected motion')
    print('Stationary baseline passed')


if __name__ == '__main__':
    with rclpy.init():
        check(rclpy.create_node('baseline_check'))
