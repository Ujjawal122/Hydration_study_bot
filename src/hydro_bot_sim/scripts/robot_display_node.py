#!/usr/bin/env python3
import sys
import rclpy
from rclpy.node import Node
from std_msgs.msg import Bool, Float32, String

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


class RobotDisplayNode(Node):
    """ROS 2 bridge node driving the PyQt6 robot screen dashboard."""

    def __init__(self, ui):
        super().__init__('robot_display_node')
        self.ui = ui

        # Publishers
        self.question_pub = self.create_publisher(String, '/hydrobot/user_question', 10)
        self.mic_pub = self.create_publisher(Bool, '/hydrobot/mic_trigger', 10)
        self.snooze_pub = self.create_publisher(Bool, '/hydrobot/snooze', 1)
        self.create_subscription(String, '/hydrobot/reminder_state',
                                 lambda msg: self.ui.show_phase(msg.data), 1)
        self.weight_pub = self.create_publisher(Float32, '/bottle_weight_grams', 10)

        # Subscribers
        self.create_subscription(Float32, '/hydrobot/stable_weight_grams',
                                 lambda msg: self.ui.confirm_weight(msg.data), 1)
        self.create_subscription(String, '/hydrobot/display_alert', self.on_alert, 10)
        self.create_subscription(String, '/hydrobot/hydration_log', self.on_hydration_log, 10)
        self.create_subscription(Bool, '/hydrobot/trigger_nudge', self.on_nudge, 10)
        self.create_subscription(String, '/hydrobot/user_question', self.on_question, 10)
        self.create_subscription(String, '/hydrobot/ai_answer', self.on_answer, 10)
        self.create_subscription(String, '/hydrobot/ai_status', self.on_ai_status, 10)
        self.create_subscription(String, '/hydrobot/speech_status', self.on_speech_status, 10)

        self.get_logger().info('HydroBot PyQt6 Display Dashboard Active!')

    def on_alert(self, msg: String):
        self.ui.set_alert(msg.data)

    def on_hydration_log(self, msg: String):
        self.ui.set_hydration_log(msg.data)

    def on_nudge(self, msg: Bool):
        self.ui.set_nudge_state(msg.data)

    def on_question(self, msg: String):
        self.ui.append_chat('You', msg.data)

    def on_answer(self, msg: String):
        self.ui.append_chat('HydroBot (Groq)', msg.data)

    def on_ai_status(self, msg: String):
        self.ui.set_status(f'AI: {msg.data}')

    def on_speech_status(self, msg: String):
        self.ui.set_status(f'Speech: {msg.data}')


class HydroBotScreen(QMainWindow):
    """Lightweight PyQt6 robot face & AI study dashboard."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle('HydroBot — Study & Hydration Companion')
        self.resize(620, 680)
        self.simulated_weight = 750.0
        self.ros_node = None
        self.on_stand = True

        self.setStyleSheet("""
            QMainWindow, QWidget { background-color: #12161f; color: #e6edf3; }
            QLabel#FaceLabel {
                background-color: #1b2230;
                border: 2px solid #00d9f2;
                border-radius: 14px;
                padding: 14px;
                color: #00d9f2;
            }
            QLabel#AlertBox {
                background-color: #1b2230;
                border-radius: 10px;
                padding: 10px;
                border: 1px solid #2d3748;
            }
            QTextEdit {
                background-color: #0d1117;
                border: 1px solid #2d3748;
                border-radius: 10px;
                padding: 8px;
                font-size: 13px;
            }
            QLineEdit {
                background-color: #1b2230;
                border: 1px solid #3b475e;
                border-radius: 8px;
                padding: 8px 12px;
                font-size: 13px;
            }
            QPushButton {
                background-color: #0099b8;
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 8px 14px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #00b8dc; }
            QPushButton#SecondaryBtn { background-color: #283246; }
            QPushButton#SecondaryBtn:hover { background-color: #364460; }
        """)

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setSpacing(10)
        layout.setContentsMargins(14, 14, 14, 14)

        # Robot Face / Mood Banner
        self.face_label = QLabel('( ^ ‿ ^ )   STUDY FOCUS')
        self.face_label.setObjectName('FaceLabel')
        self.face_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.face_label.setFont(QFont('Monospace', 18, QFont.Weight.Bold))
        layout.addWidget(self.face_label)

        # Alert & Hydration Status
        self.alert_label = QLabel('Alert: Ready to study! Stay hydrated.')
        self.alert_label.setObjectName('AlertBox')
        self.alert_label.setWordWrap(True)
        layout.addWidget(self.alert_label)
        reminder_row = QHBoxLayout()
        self.phase_label = QLabel('Water reminder · Idle')
        self.snooze_btn = QPushButton('Snooze')
        self.snooze_btn.setEnabled(False)
        self.snooze_btn.clicked.connect(self.snooze)
        reminder_row.addWidget(self.phase_label)
        reminder_row.addWidget(self.snooze_btn)
        layout.addLayout(reminder_row)

        self.hydration_label = QLabel('Hydration: 550 ml remaining (750 g total)')
        self.hydration_label.setStyleSheet('color: #8b9bb4; font-size: 12px;')
        layout.addWidget(self.hydration_label)

        self.scale_label = QLabel('Scale settling…')
        layout.addWidget(self.scale_label)

        # Simulated Load-Cell Test Controls
        sim_row = QHBoxLayout()
        lift_btn = QPushButton('Lift Bottle (0g)')
        lift_btn.setObjectName('SecondaryBtn')
        lift_btn.clicked.connect(lambda: self.set_load(False))

        sip_btn = QPushButton('Place After Sip (-50g)')
        sip_btn.setObjectName('SecondaryBtn')
        sip_btn.clicked.connect(self._simulate_sip)

        refill_btn = QPushButton('Refill (750g)')
        refill_btn.setObjectName('SecondaryBtn')
        refill_btn.clicked.connect(self._refill)
        self.scale_buttons = (lift_btn, sip_btn, refill_btn)
        self.set_load(True)

        sim_row.addWidget(lift_btn)
        sim_row.addWidget(sip_btn)
        sim_row.addWidget(refill_btn)
        layout.addLayout(sim_row)

        # AI Study Q&A Chat History
        self.chat_box = QTextEdit()
        self.chat_box.setReadOnly(True)
        self.chat_box.setPlaceholderText('Ask HydroBot any study question below...')
        layout.addWidget(self.chat_box, stretch=1)

        self.status_label = QLabel('AI: IDLE')
        self.status_label.setStyleSheet('color: #7ee787; font-size: 12px;')
        layout.addWidget(self.status_label)

        # Question Input Row
        input_row = QHBoxLayout()
        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText('Type a study question (e.g., Explain PID control)...')
        self.input_field.returnPressed.connect(self._send_question)

        ask_btn = QPushButton('Ask Groq')
        ask_btn.clicked.connect(self._send_question)

        mic_btn = QPushButton('Mic (5s)')
        mic_btn.setObjectName('SecondaryBtn')
        mic_btn.clicked.connect(self._trigger_mic)

        input_row.addWidget(self.input_field, stretch=1)
        input_row.addWidget(ask_btn)
        input_row.addWidget(mic_btn)
        layout.addLayout(input_row)

    def attach_node(self, node: RobotDisplayNode):
        self.ros_node = node
        self.scale_timer = QTimer(self)
        self.scale_timer.timeout.connect(self.publish_weight)
        self.scale_timer.start(100)

    def _send_question(self):
        text = self.input_field.text().strip()
        if not text or not self.ros_node:
            return
        self.input_field.clear()
        self.ros_node.question_pub.publish(String(data=text))

    def _trigger_mic(self):
        if self.ros_node:
            self.ros_node.mic_pub.publish(Bool(data=True))

    def set_load(self, on_stand):
        self.on_stand = on_stand
        self.scale_label.setText('Scale settling…')
        for button in self.scale_buttons:
            button.setEnabled(False)

    def publish_weight(self):
        grams = self.simulated_weight if self.on_stand else 0.0
        self.ros_node.weight_pub.publish(Float32(data=grams))

    def confirm_weight(self, grams):
        if grams != (self.simulated_weight if self.on_stand else 0.0):
            return
        lift, sip, refill = self.scale_buttons
        lift.setEnabled(self.on_stand)
        sip.setEnabled(not self.on_stand)
        refill.setEnabled(not self.on_stand or grams < 750)
        self.scale_label.setText(f'Scale stable · {grams:.0f} g' if grams else 'Bottle lifted')

    def _simulate_sip(self):
        self.simulated_weight = max(200.0, self.simulated_weight - 50.0)
        self.set_load(True)

    def _refill(self):
        self.simulated_weight = 750.0
        self.hydration_label.setText('Hydration: 550 ml remaining (750 g total)')
        self.set_load(True)

    def show_phase(self, phase):
        labels = {'IDLE': 'Idle', 'WAIT': 'Waiting for a sip',
                  'APPROACH': 'Approaching', 'STOP': 'Stopped · waiting for a sip'}
        self.phase_label.setText(f'Water reminder · {labels.get(phase, phase)}')
        self.snooze_btn.setEnabled(phase != 'IDLE')

    def snooze(self):
        self.snooze_btn.setEnabled(False)
        self.ros_node.snooze_pub.publish(Bool(data=True))

    def set_alert(self, text: str):
        self.alert_label.setText(f'Alert: {text}')

    def set_hydration_log(self, text: str):
        self.hydration_label.setText(f'Hydration: {text}')

    def set_nudge_state(self, nudging: bool):
        if nudging:
            self.face_label.setText('( o _ o )   DRINK WATER!')
            self.face_label.setStyleSheet(
                'background-color: #2d1b22; border: 2px solid #ff6b6b; '
                'border-radius: 14px; padding: 14px; color: #ff6b6b;'
            )
        else:
            self.face_label.setText('( ^ ‿ ^ )   STUDY FOCUS')
            self.face_label.setStyleSheet('')

    def append_chat(self, speaker: str, text: str):
        color = '#79c0ff' if speaker == 'You' else '#a5d6ff'
        self.chat_box.append(f'<b style="color:{color};">{speaker}:</b> {text}<br>')

    def set_status(self, text: str):
        self.status_label.setText(text)


def main(args=None):
    rclpy.init(args=args)
    app = QApplication(sys.argv)
    ui = HydroBotScreen()
    node = RobotDisplayNode(ui)
    ui.attach_node(node)
    ui.show()

    ros_timer = QTimer()
    ros_timer.timeout.connect(lambda: rclpy.spin_once(node, timeout_sec=0.0))
    ros_timer.start(50)

    exit_code = app.exec()
    node.destroy_node()
    rclpy.shutdown()
    sys.exit(exit_code)


if __name__ == '__main__':
    main()
