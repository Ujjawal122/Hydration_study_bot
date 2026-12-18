#!/usr/bin/env python3
import random 
import rclpy 
from rclpy.node import Node
from sensor_msgs.msg import LaserScan
from geometry_msgs.msg import Twist
from std_msgs.msg import Bool

class HydroBotDeskController(Node):
    def __init__(self):
        super().__init__('hydro_bot_desk_controller')

        # Publishers & Subscribers
        self.cmd_pub = self.create_publisher(Twist, '/cmd_vel', 10)
        self.cliff_sub = self.create_subscription(LaserScan, '/cliff_front', self.cliff_callback, 10)
        self.front_sub = self.create_subscription(LaserScan, '/front_scan', self.front_callback, 10)
        self.nudge_sub = self.create_subscription(Bool, '/hydrobot/trigger_nudge', self.nudge_callback, 10)

        # State variables
        self.cliff_detected = False
        self.obstacle_ahead = False
        self.nudge_active = False
        self.nudge_tick = 0
        self.recovery_steps = 0
        self.turn_direction = 1.0
        self.obstacle_turn_direction = 1.0

        # Control loop at 10 Hz
        self.timer = self.create_timer(0.1, self.control_loop)
        self.get_logger().info('HydroBot Desk Safety & Roaming Controller Active!')

    def cliff_callback(self, msg: LaserScan):
        # Desk surface is ~0.04m below sensor; any ray >0.12m or inf means table edge!
        valid_ranges = [r for r in msg.ranges if msg.range_min < r < msg.range_max]
        edge_seen = (len(valid_ranges) < len(msg.ranges)) or (not valid_ranges) or (max(valid_ranges) > 0.12)
        if edge_seen:
            if not self.cliff_detected:
                self.get_logger().warning('TABLE EDGE DETECTED! Reversing & turning away...')
                self.turn_direction = random.choice([-1.0, 1.0])
            self.cliff_detected = True
            self.recovery_steps = 26  # 1.0s reverse + 1.6s turn (~110 deg)
        else:
            self.cliff_detected = False

    def front_callback(self, msg: LaserScan):
        valid_ranges = [r for r in msg.ranges if msg.range_min < r < msg.range_max]
        if not valid_ranges:
            self.obstacle_ahead = False
            return

        closest = min(valid_ranges)
        if not self.obstacle_ahead and closest < 0.25:
            self.obstacle_ahead = True
            self.obstacle_turn_direction = random.choice([-1.0, 1.0])
            self.get_logger().info(f'Obstacle detected at {closest:.2f}m! Stopping & turning.')
        elif self.obstacle_ahead and closest > 0.30:
            self.obstacle_ahead = False

    def nudge_callback(self, msg: Bool):
        self.nudge_active = msg.data
        if not self.nudge_active:
            self.nudge_tick = 0

    def control_loop(self):
        cmd = Twist()

        # Priority 1: Cliff / Table Edge Recovery
        if self.cliff_detected or self.recovery_steps > 0:
            if self.recovery_steps > 16:
                cmd.linear.x = -0.10  # Back away from edge
            else:
                cmd.angular.z = 1.2 * self.turn_direction  # Turn away from edge
            self.recovery_steps = max(0, self.recovery_steps - 1)

        # Priority 2: Desk Clutter Avoidance (Laptop, Notebook, Mug)
        elif self.obstacle_ahead:
            cmd.linear.x = 0.0
            cmd.angular.z = 1.0 * self.obstacle_turn_direction

        # Priority 3: Hydration Nudge (gentle wiggle in place to get attention)
        elif self.nudge_active:
            self.nudge_tick += 1
            cmd.angular.z = 0.9 if (self.nudge_tick // 4) % 2 == 0 else -0.9

        # Priority 4: Gentle Desk Patrol
        else:
            cmd.linear.x = 0.10

        self.cmd_pub.publish(cmd)

def main(args=None):
    rclpy.init(args=args)
    node = HydroBotDeskController()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()
    
    
    