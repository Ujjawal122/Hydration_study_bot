"""Exercise the Qt dashboard without a display server, ROS graph or real history."""
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/hydro_bot_sim/scripts'))
from daily_schedule import DailySchedule
from robot_display_node import QApplication, HydroBotScreen, String


class TestDashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.ui = HydroBotScreen()
        self.addCleanup(self.ui.close)
        self.addCleanup(self.ui.face.timer.stop)

    def test_week_and_countdown(self):
        store = DailySchedule(':memory:', {})
        self.addCleanup(store.db.close)
        now = datetime(2026, 1, 3, 12)
        for age in [7, 6, 0, 0]:
            store.record_sip(now - timedelta(days=age), 50, 500)
        week = store.week(now)
        self.assertEqual([ml for _, ml in week], [50, 0, 0, 0, 0, 0, 100])
        self.ui.dashboard(String(data=json.dumps({
            'week': week, 'sips': 2, 'mode': 'Break', 'remaining_sec': 64, 'quiet': True,
        })))
        self.assertEqual(self.ui.timer_label.text(), '01:04')
        self.assertTrue(self.ui.face.resting)
        self.assertIn('100 ml', self.ui.daily_label.text())
        self.ui.dashboard(String(data='{}'))
        self.assertEqual(self.ui.chart.days[-1][1], 100)

    def test_sip_and_refill(self):
        self.ui.confirm_weight(750)
        lift, sip, refill = self.ui.scale_buttons
        lift.click()
        self.assertFalse(sip.isEnabled())
        self.ui.confirm_weight(0)
        sip.click()
        self.ui.confirm_weight(700)
        self.assertEqual(self.ui.level.value(), 500)
        refill.click()
        self.ui.confirm_weight(750)
        self.assertEqual(self.ui.level.value(), 550)

    def test_discovery_before_and_after_attachment(self):
        self.ui.refresh_services()
        self.ui.publish_weight()
        self.ui.snooze()
        self.assertFalse(self.ui.ask_btn.isEnabled())
        self.assertFalse(self.ui.mic_btn.isEnabled())

        node = Mock()
        node.count_publishers.return_value = 1
        node.count_subscribers.return_value = 1
        self.ui.attach_node(node)
        self.addCleanup(self.ui.services.stop)
        self.addCleanup(self.ui.scale_timer.stop)
        node.count_publishers.assert_called_once_with('/hydrobot/ai_answer')
        node.count_subscribers.assert_called_once_with('/hydrobot/mic_trigger')
        self.assertTrue(self.ui.ask_btn.isEnabled())
        self.assertTrue(self.ui.mic_btn.isEnabled())

    def test_offline_and_snooze(self):
        node = Mock()
        node.count_publishers.return_value = 0
        node.count_subscribers.return_value = 0
        self.ui.ros_node = node
        self.ui.refresh_services()
        self.assertFalse(self.ui.ask_btn.isEnabled())
        self.assertFalse(self.ui.mic_btn.isEnabled())
        self.ui.show_phase('WAIT')
        self.ui.snooze_btn.click()
        node.snooze_pub.publish.assert_called_once()

    def test_literal_chat(self):
        self.ui.append_chat('You', '<b>example</b>')
        self.assertIn('<b>example</b>', self.ui.chat_box.toPlainText())
