"""Action contract and passing-state tests; not a physics simulation."""

import importlib.util
import math
from pathlib import Path
import unittest

import agent


SOURCE = Path(__file__).resolve().parent / "v45_reference" / "agent_v45.py"
spec = importlib.util.spec_from_file_location("frozen_v45", SOURCE)
baseline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(baseline)


def observation(wet=.97, gap=18., dn=.4, speed=25., slide=False,
                half_width=8., curvature=.001, phase="race"):
    return {
        "phase": phase,
        "weather": {"condition": "wet" if wet >= .5 else "dry",
                    "track_wetness": wet, "rain_intensity": 0.},
        "self": {"status": "racing", "pit_state": 0, "pit_stops": 0,
                 "lap": 0, "compound": "soft", "n": 0.,
                 "speed_mps": speed, "heading_error": 0.,
                 "yaw_rate": 0., "front_sliding": slide,
                 "rear_sliding": slide, "steer": 0., "ers_soc_mj": 3.},
        "preview": {"rows": [
            [15. * i, curvature, 0., half_width, half_width, 1]
            for i in range(1, 9)]},
        "rivals": ([] if gap is None else [{
            "seat": 2, "status": "racing", "gap_m": gap,
            "dn": dn, "speed_mps": 15.}]),
    }


class PassingTests(unittest.TestCase):
    def setUp(self):
        baseline.init({})
        agent.init({})

    def compare(self, o):
        before = baseline.act(o)
        after = agent.act(o)
        self.assertEqual(set(before), set(after))
        for field in before:
            if field != "steer":
                self.assertEqual(before[field], after[field], field)
        self.assertTrue(math.isfinite(after["steer"]))
        self.assertLessEqual(abs(after["steer"]), 1.)
        max_change = (agent.PASSING["maximum_abs_steer_change_wet"]
                      if agent._weather(o) >= .6 else
                      agent.PASSING["maximum_abs_steer_change_dry"])
        self.assertLessEqual(abs(after["steer"] - before["steer"]),
                             max_change + 1e-9)
        return before, after

    def test_no_rival_preserves_v45(self):
        o = observation(gap=None)
        for _ in range(60):
            self.assertEqual(*self.compare(o))

    def test_slow_and_narrow_or_curvy_no_overtake(self):
        for kw in ({"speed": 12.}, {"half_width": 5.5},
                   {"curvature": .02}, {"phase": "qualifying"}):
            with self.subTest(kw=kw):
                self.setUp()
                self.assertEqual(*self.compare(observation(**kw)))

    def test_sliding_preserves_v45(self):
        o = observation(slide=True)
        self.assertEqual(*self.compare(o))
        self.assertEqual(agent._passing_seat, None)

    def test_active_passing_changes_steering_but_not_brake_or_throttle(self):
        o = observation()
        changed = 0
        for _ in range(85):
            before, after = self.compare(o)
            changed += after["steer"] != before["steer"]
        self.assertGreater(changed, 0)
        self.assertEqual(agent._passing_seat, 2)
        self.assertAlmostEqual(agent._passing_progress_n, -2.55)

    def test_pass_remains_in_lateral_lane_until_rival_recedes(self):
        o = observation()
        for _ in range(70):
            self.compare(o)
        self.assertEqual(agent._passing_seat, 2)
        o["rivals"][0]["gap_m"] = -5.
        self.compare(o)
        self.assertEqual(agent._passing_seat, 2)
        o["rivals"][0]["gap_m"] = -15.
        self.compare(o)
        self.assertIsNone(agent._passing_seat)
        for _ in range(80):
            self.compare(o)
        self.assertAlmostEqual(agent._passing_progress_n, 0.)

    def test_abort_immediately_on_slide(self):
        o = observation()
        for _ in range(30):
            self.compare(o)
        o["self"]["rear_sliding"] = True
        before, after = self.compare(o)
        self.assertEqual(before, after)
        self.assertIsNone(agent._passing_seat)
        self.assertEqual(agent._passing_progress_n, 0.)

    def test_blocked_adjacent_lane_preserves_v45(self):
        o = observation()
        o["rivals"].append({"seat": 3, "status": "racing",
                            "gap_m": 12., "dn": -2.6,
                            "speed_mps": 25.})
        self.assertEqual(*self.compare(o))
        self.assertIsNone(agent._passing_seat)

    def test_maximum_yaw_aborts(self):
        o = observation()
        for _ in range(30):
            self.compare(o)
        o["self"]["yaw_rate"] = .24
        self.assertEqual(*self.compare(o))
        self.assertIsNone(agent._passing_seat)

    def test_reset_and_qualifying_exact_v45(self):
        o = observation()
        self.compare(o)
        agent.init({})
        baseline.init({})
        o["phase"] = "qualifying"
        self.assertEqual(*self.compare(o))


if __name__ == "__main__":
    unittest.main()
