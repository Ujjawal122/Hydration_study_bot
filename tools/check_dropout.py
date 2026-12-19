"""Run the actual ROS controller on private test topics without Gazebo."""
from pathlib import Path
import sys
import time

import rclpy
from geometry_msgs.msg import Twist
from rclpy.executors import SingleThreadedExecutor
from sensor_msgs.msg import LaserScan
from std_msgs.msg import String

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/hydro_bot_sim/scripts'))
from desk_patrol_node import HydroBotDeskController


def run():
    controller = HydroBotDeskController()
    probe = rclpy.create_node('dropout_probe')
    executor = SingleThreadedExecutor()
    executor.add_node(controller)
    executor.add_node(probe)
    scans = {name: probe.create_publisher(LaserScan, topic, 1)
             for name, topic in [('front', '/front_scan'), ('cliff', '/cliff_front')]}
    requests = probe.create_publisher(Twist, '/cmd_vel', 1)
    speeds, states = [], []
    probe.create_subscription(Twist, '/hydrobot/safe_cmd_vel',
                              lambda msg: speeds.append(msg.linear.x), 1)
    probe.create_subscription(String, '/hydrobot/motion_status',
                              lambda msg: states.append(msg.data), 1)
    cmd = Twist()
    cmd.linear.x = 0.03

    def stream(missing, duration):
        deadline = time.monotonic() + duration
        while time.monotonic() < deadline:
            for name, pub in scans.items():
                if name == missing:
                    continue
                scan = LaserScan()
                scan.header.stamp = probe.get_clock().now().to_msg()
                scan.header.frame_id, count = controller.gate.FRAMES[name]
                scan.range_min, scan.range_max = 0.01, 1.5
                scan.ranges = [0.5 if name == 'front' else 0.04] * count
                pub.publish(scan)
            requests.publish(cmd)
            until = time.monotonic() + 0.04
            while time.monotonic() < until:
                executor.spin_once(timeout_sec=0.005)

    try:
        for missing in scans:
            stream(None, 1.0)
            if not speeds or speeds[-1] != 0.03:
                raise SystemExit(f'Expected forward motion, saw {states[-3:]}')
            stream(missing, 0.6)
            if states[-1] != 'STALE_' + missing.upper() or speeds[-3:] != [0.] * 3:
                raise SystemExit(f'Failed dropout: {states[-3:]}, {speeds[-3:]}')
            print(missing, states[-1], speeds[-1])
    finally:
        executor.shutdown()
        controller.destroy_node()
        probe.destroy_node()


if __name__ == '__main__':
    # Remap both nodes so no test command can reach the simulation bridge.
    args = ['--ros-args']
    for topic in ['/cmd_vel', '/front_scan', '/cliff_front', '/hydrobot/safe_cmd_vel',
                  '/hydrobot/motion_status']:
        args.extend(['-r', f'{topic}:=/dropout_test{topic}'])
    with rclpy.init(args=args):
        run()
