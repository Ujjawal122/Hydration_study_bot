#!/usr/bin/env python3
from datetime import date
from html import escape
import json
import math
import sys
import time
from dashboard_art import Companion, WaterChart
import rclpy
from rclpy.node import Node
from std_msgs.msg import Bool, Float32, String

from PyQt6.QtCore import Qt, QTimer

from PyQt6.QtWidgets import (
    QApplication,
    QFrame, QProgressBar, QScrollArea, QSizePolicy,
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
        self.create_subscription(String, '/hydrobot/dashboard', self.ui.dashboard, 1)
        self.create_subscription(String, '/hydrobot/daily_summary', self.on_summary, 1)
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

    def on_summary(self, msg: String):
        if msg.data.startswith('History error'):
            self.ui.set_alert(msg.data)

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
        self.resize(860, 740)
        self.simulated_weight = 750.0
        self.ros_node: RobotDisplayNode | None = None
        self.on_stand = True

        self.setStyleSheet("""
            QMainWindow, QScrollArea, #root { background: #edf3f6; border: none; }
            QWidget { color:#153549; font: 13px "DejaVu Sans"; }
            QLabel { background: transparent; }
            #card { background: white; border-radius: 16px; }
            #hero { background: #142f45; border-radius: 20px; }
            #hero QLabel { color:white; }
            #hero #phase { color: #71e7cf; font-weight: bold; }
            #hero #timer { font-size: 34px; font-weight: bold; }
            #hero #mode { color: #bdd6e5; }
            #title { font-size: 23px; font-weight:bold; }
            #heading { font-size:16px; font-weight:bold; }
            #metric { font-size:22px; font-weight:bold; color:#007a72; }
            #muted { color:#506b7c; font-size:12px; }
            QLineEdit, QTextEdit { background:#f3f7fa; border:1px solid #dce7ec;
                padding:8px; border-radius:9px; selection-background-color:#007a72; }
            QPushButton { border:none; background:#007a72; color:white; padding:10px 13px;
                border-radius:9px; font-weight:bold; }
            QPushButton:hover { background:#00645f; }
            QPushButton#secondary { background:#dcf3ef; color:#00665f; }
            QPushButton#secondary:hover { background:#c4e8e3; }
            QPushButton:disabled, QPushButton#secondary:disabled { background:#e9eff3; color:#738796; }
            #hero QPushButton:disabled { background:#27465e; color:#adc1cd; }
            QPushButton:focus, QLineEdit:focus { border:2px solid #4ca9d4; }
            QProgressBar { background:#e4eff4; border:none; border-radius:5px; }
            QProgressBar::chunk { background:#2597ce; border-radius:5px; }
        """)

        def label(text, style):
            item = QLabel(text)
            item.setTextFormat(Qt.TextFormat.PlainText)
            item.setObjectName(style)
            return item

        def panel(style='card', horizontal=False):
            frame = QFrame()
            frame.setObjectName(style)
            box = QHBoxLayout(frame) if horizontal else QVBoxLayout(frame)
            box.setContentsMargins(18, 15, 18, 15)
            box.setSpacing(9)
            return frame, box

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.setCentralWidget(scroll)
        root = QWidget()
        root.setObjectName('root')
        scroll.setWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(20, 14, 20, 18)
        layout.setSpacing(13)
        header = QHBoxLayout()
        header.addWidget(label('HydroBot', 'title'))
        header.addStretch()
        self.connection = label('Waiting for ROS data…', 'muted')
        header.addWidget(self.connection)
        layout.addLayout(header)

        banner, row = panel('hero', True)
        self.face = Companion()
        row.addWidget(self.face)
        message = QVBoxLayout()
        message.addStretch()
        self.phase_label = label('Ready to study', 'phase')
        self.alert_label = label('Stay hydrated during your study session.', 'alert')
        self.alert_label.setWordWrap(True)
        message.addWidget(self.phase_label)
        message.addWidget(self.alert_label)
        message.addStretch()
        row.addLayout(message, 1)
        clock = QVBoxLayout()
        self.mode_label = label('Study timer', 'mode')
        self.timer_label = label('--:--', 'timer')
        self.snooze_btn = QPushButton('Snooze')
        self.snooze_btn.setEnabled(False)
        self.snooze_btn.clicked.connect(self.snooze)
        for item in (self.mode_label, self.timer_label, self.snooze_btn):
            clock.addWidget(item)
        row.addLayout(clock)
        layout.addWidget(banner)

        cards = QHBoxLayout()
        cards.setSpacing(13)
        history, left = panel()
        left.addWidget(label('Water intake  ·  7 days', 'heading'))
        self.daily_label = label('Today  —', 'metric')
        left.addWidget(self.daily_label)
        self.chart = WaterChart()
        left.addWidget(self.chart)
        cards.addWidget(history, 6)

        bottle, right = panel()
        right.addWidget(label('Simulated bottle', 'heading'))
        self.water_label = label('550 ml remaining', 'metric')
        right.addWidget(self.water_label)
        self.level = QProgressBar()
        self.level.setRange(0, 550)
        self.level.setValue(550)
        self.level.setTextVisible(False)
        self.level.setFixedHeight(10)
        self.level.setAccessibleName('Water remaining in millilitres')
        right.addWidget(self.level)
        self.scale_label = label('Scale settling…', 'muted')
        right.addWidget(self.scale_label)
        self.hydration_label = label('Lift the bottle to simulate a sip.', 'muted')
        self.hydration_label.setWordWrap(True)
        right.addWidget(self.hydration_label)
        right.addStretch()
        controls = QHBoxLayout()
        lift = QPushButton('Lift bottle')
        lift.clicked.connect(lambda: self.set_load(False))
        sip = QPushButton('Return −50 ml')
        sip.clicked.connect(self._simulate_sip)
        refill = QPushButton('Refill')
        refill.setObjectName('secondary')
        refill.clicked.connect(self._refill)
        self.scale_buttons = (lift, sip, refill)
        for button in self.scale_buttons:
            controls.addWidget(button)
        right.addLayout(controls)
        self.set_load(True)
        cards.addWidget(bottle, 5)
        layout.addLayout(cards)

        chat, box = panel()
        heading = QHBoxLayout()
        heading.addWidget(label('Study assistant', 'heading'))
        self.status_label = label('Checking services…', 'muted')
        self.status_label.setWordWrap(True)
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        heading.addWidget(self.status_label, 1)
        box.addLayout(heading)
        self.chat_box = QTextEdit()
        self.chat_box.setReadOnly(True)
        self.chat_box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.chat_box.setMinimumHeight(80)
        self.chat_box.setPlaceholderText('Your questions and answers appear here.')
        box.addWidget(self.chat_box, 1)
        inputs = QHBoxLayout()
        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText('Ask a study question…')
        self.input_field.returnPressed.connect(self._send_question)
        self.ask_btn = QPushButton('Ask')
        self.ask_btn.clicked.connect(self._send_question)
        self.mic_btn = QPushButton('Mic')
        self.mic_btn.setObjectName('secondary')
        self.mic_btn.clicked.connect(self._trigger_mic)
        inputs.addWidget(self.input_field, 1)
        inputs.addWidget(self.mic_btn)
        inputs.addWidget(self.ask_btn)
        box.addLayout(inputs)
        layout.addWidget(chat, 1)
        self.last_data = float('-inf')
        self.last_weight = float('-inf')
        self.last_services = None

    def dashboard(self, msg):
        try:
            data = json.loads(msg.data)
            days = data['week']
            if len(days) != 7:
                return
            days = [(date.fromisoformat(d).isoformat(), float(v)) for d, v in days]
            if any(not math.isfinite(v) or v < 0 for _, v in days):
                return
            count = int(data['sips'])
            minutes, seconds = divmod(int(data['remaining_sec']), 60)
            quiet = data['quiet']
            mode = data['mode']
        except (KeyError, ValueError, TypeError, OverflowError):
            return
        self.last_data = time.monotonic()
        self.connection.setText('Quiet hours' if quiet else '●  Connected')
        self.chart.set_days(days)
        self.daily_label.setText(f"Today   {days[-1][1]:.0f} ml   ·   {count} {'sip' if count == 1 else 'sips'}")
        self.mode_label.setText(mode)
        self.timer_label.setText(f'{minutes:02}:{seconds:02}')
        self.face.resting = quiet or mode == 'Break'

    def refresh_services(self):
        node = self.ros_node
        ai = node is not None and node.count_publishers('/hydrobot/ai_answer') > 0
        voice = node is not None and node.count_subscribers('/hydrobot/mic_trigger') > 0
        if (ai, voice) != self.last_services:
            self.last_services = ai, voice
            self.input_field.setEnabled(ai)
            self.ask_btn.setEnabled(ai)
            self.mic_btn.setEnabled(ai and voice)
            self.status_label.setText('AI ready' if ai else 'AI offline · launch with enable_ai:=true')
            self.mic_btn.setToolTip('Enable AI and voice to use the microphone')
        if time.monotonic() - self.last_weight > 3:
            self.scale_label.setText('Waiting for scale…')
            for button in self.scale_buttons:
                button.setEnabled(False)
        if time.monotonic() - self.last_data > 3:
            self.connection.setText('Waiting for hydration data…')
            self.timer_label.setText('--:--')
            self.snooze_btn.setEnabled(False)

    def attach_node(self, node: RobotDisplayNode):
        self.ros_node = node
        self.scale_timer = QTimer(self)
        self.scale_timer.timeout.connect(self.publish_weight)
        self.scale_timer.start(100)
        self.services = QTimer(self)
        self.services.timeout.connect(self.refresh_services)
        self.services.start(1000)
        self.refresh_services()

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
        if self.ros_node is None:
            return
        grams = self.simulated_weight if self.on_stand else 0.0
        self.ros_node.weight_pub.publish(Float32(data=grams))

    def confirm_weight(self, grams):
        if grams != (self.simulated_weight if self.on_stand else 0.0):
            return
        self.level.setValue(int(self.simulated_weight - 200))
        self.water_label.setText(f'{self.level.value()} ml remaining')
        self.last_weight = time.monotonic()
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
        self.hydration_label.setText('Bottle refilled.')
        self.set_load(True)

    def show_phase(self, phase):
        labels = {'IDLE': 'Idle', 'WAIT': 'Waiting for a sip',
                  'APPROACH': 'Approaching', 'STOP': 'Stopped · waiting for a sip'}
        self.face.phase = phase
        self.phase_label.setText('Ready to study' if phase == 'IDLE' else labels.get(phase, phase))
        self.snooze_btn.setEnabled(phase != 'IDLE')

    def snooze(self):
        self.snooze_btn.setEnabled(False)
        if self.ros_node is not None:
            self.ros_node.snooze_pub.publish(Bool(data=True))

    def set_alert(self, text: str):
        self.alert_label.setText(text)

    def set_hydration_log(self, text: str):
        self.face.celebrate()
        self.hydration_label.setText(text)

    def set_nudge_state(self, nudging: bool):
        self.show_phase('WAIT' if nudging else 'IDLE')

    def append_chat(self, speaker: str, text: str):
        color = '#007a72' if speaker == 'You' else '#3454a5'
        self.chat_box.append(f'<b style="color:{color};">{escape(speaker)}:</b> {escape(text)}<br>')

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
    ros_timer.start(15)

    exit_code = app.exec()
    node.destroy_node()
    rclpy.shutdown()
    sys.exit(exit_code)


if __name__ == '__main__':
    main()
