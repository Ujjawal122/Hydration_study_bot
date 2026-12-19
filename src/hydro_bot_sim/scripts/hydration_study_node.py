#!/usr/bin/env python3
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions
from std_msgs.msg import String, Float32, Bool

class HydrationStudyNode(Node):
    def __init__(self):
        super().__init__('hydration_study_node')

        # Publishers (to Display UI, Motion Nudge, and Hydration Logs)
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
        if min(self.study_duration_sec, self.hydration_interval_sec) <= 0:
            raise ValueError('Study and hydration intervals must be positive seconds')
        self.elapsed_study = 0
        self.elapsed_hydration = 0

        # Bottle tracking state
        self.baseline_weight = 750.0         # Full bottle + bottle weight (grams)
        self.bottle_lifted = False
        self.state = 'STUDY_FOCUS'

        # 1 Hz state machine loop
        self.timer = self.create_timer(1.0, self.tick)
        self.get_logger().info('HydroBot Hydration & Study State Machine Started!')

    def weight_callback(self, msg: Float32):
        current_weight = msg.data

        # Detect bottle lifted off the robot base (< 100g means empty slot)
        if current_weight < 100.0 and not self.bottle_lifted:
            self.bottle_lifted = True
            self.get_logger().info('Bottle lifted! Waiting for sip completion...')

        # Detect bottle placed back down
        elif current_weight >= 100.0 and self.bottle_lifted:
            self.bottle_lifted = False
            drank_grams = max(0.0, self.baseline_weight - current_weight)
            self.baseline_weight = current_weight

            if drank_grams >= 20.0:  # ~20 ml minimum sip
                self.elapsed_hydration = 0
                self.state = 'STUDY_FOCUS'
                self.nudge_pub.publish(Bool(data=False))
                remaining_ml = max(0.0, current_weight - 200.0)
                log_msg = f'Sip logged: {drank_grams:.0f} ml | Remaining: {remaining_ml:.0f} ml'
                self.log_pub.publish(String(data=log_msg))
                self.ui_pub.publish(String(data=f'Great job! {log_msg}'))
                self.get_logger().info(log_msg)

    def tick(self):
        self.elapsed_study += 1
        self.elapsed_hydration += 1

        # Check Study Break
        if self.elapsed_study >= self.study_duration_sec:
            self.state = 'BREAK_TIME'
            self.ui_pub.publish(String(data='Study block complete! Take a 5-minute break.'))
            self.elapsed_study = 0

        # Check Hydration Due
        if self.elapsed_hydration >= self.hydration_interval_sec and self.state != 'HYDRATION_DUE':
            self.state = 'HYDRATION_DUE'
            self.ui_pub.publish(String(data='Time to drink water! Take a sip to reset timer.'))
            self.nudge_pub.publish(Bool(data=True))
            self.get_logger().warning('HYDRATION DUE: Nudging user on desk!')

def main(args=None):
    try:
        with rclpy.init(args=args, signal_handler_options=SignalHandlerOptions.SIGTERM):
            node = HydrationStudyNode()
            try:
                rclpy.spin(node)
            finally:
                node.destroy_node()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass


if __name__ == '__main__':
    main()
