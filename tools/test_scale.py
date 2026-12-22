"""Deterministic scale tests without ROS discovery or Gazebo."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/hydro_bot_sim/scripts'))
from hydration_study_node import BottleScale


class TestScale(unittest.TestCase):
    def setUp(self):
        self.scale = BottleScale()
        self.now = 0.
        self.sips = []

    def feed(self, *values):
        for value in values:
            self.now += 0.1
            weight, sip = self.scale.read(value, self.now)
            if sip:
                self.sips.append(sip)
        return weight

    def hold(self, value):
        return self.feed(*([value] * 6))

    def test_refill_on_stand(self):
        for value in [750, 0, 700, 750, 0, 700]:
            self.hold(value)
        self.assertEqual(self.sips, [50, 50])

    def test_partial_start_and_lifted_refill(self):
        for value in [0, 550, 0, 750, 0, 725]:
            self.hold(value)
        self.assertEqual(self.sips, [25])

    def test_noisy_return(self):
        self.hold(750)
        self.hold(0)
        self.assertIsNone(self.feed(300, 500, 650, 698, 702))
        self.assertEqual(self.sips, [])
        self.assertEqual(self.feed(700), 700)
        self.hold(700)
        self.assertEqual(self.sips, [50])

    def test_no_lift_or_brief_dropout(self):
        self.hold(750)
        self.feed(0, 0)
        self.hold(700)
        self.hold(0)
        self.hold(700)
        self.assertEqual(self.sips, [])

    def test_invalid_and_discontinuous_samples(self):
        self.hold(750)
        self.hold(0)
        for bad in [float('nan'), float('inf'), -1, 160, 900]:
            self.assertIsNone(self.feed(700, 700, bad))
        self.feed(700, 700)
        self.now += 1
        self.assertIsNone(self.feed(700))
        self.assertEqual(self.sips, [])

    def test_threshold_and_empty_bottle(self):
        for value in [230, 0, 220, 0, 200, 0, 200]:
            self.hold(value)
        self.assertEqual(self.sips, [20])


if __name__ == '__main__':
    unittest.main(verbosity=2)
