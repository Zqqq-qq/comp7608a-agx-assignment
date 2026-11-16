"""Unit tests for HighlandStartAssist."""
import unittest

from start_assist import HighlandStartAssist


class HighlandStartAssistTest(unittest.TestCase):
    def setUp(self):
        self.a = HighlandStartAssist()

    def test_highland_start_gets_bias(self):
        self.assertAlmostEqual(self.a.apply("highland", "qualifying", 0, 6579.0, 0.0), -0.2)
        self.assertAlmostEqual(self.a.apply("highland", "race", 0, 63.0, 0.0), -0.2)

    def test_highland_mid_lap_unchanged(self):
        self.assertEqual(self.a.apply("highland", "race", 0, 300.0, 0.1), 0.1)

    def test_lap_one_unchanged(self):
        self.assertEqual(self.a.apply("highland", "race", 1, 6579.0, 0.1), 0.1)

    def test_other_track_unchanged(self):
        self.assertEqual(self.a.apply("parkland", "qualifying", 0, 63.0, 0.1), 0.1)

    def test_clip(self):
        self.assertEqual(self.a.apply("highland", "qualifying", 0, 6579.0, -0.95), -1.0)


if __name__ == "__main__":
    unittest.main()
