"""V4.7 action bounds and safety gates; not a physics simulation."""

import importlib.util
from pathlib import Path
import unittest

import agent


SOURCE = Path(__file__).resolve().parent / "v46_reference" / "agent_v46.py"
spec = importlib.util.spec_from_file_location("frozen_v46", SOURCE)
v46 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v46)


def observation(wet=.08, speed=30., curvature=.015, n=0.,
                heading=0., yaw=0., slide=False, width=7.5,
                phase="qualifying", pit=0, rival=False):
    return {
        "phase": phase,
        "weather": {"condition": "wet" if wet >= .5 else "dry",
                    "track_wetness": wet, "rain_intensity": 0.},
        "self": {"status": "racing", "pit_state": pit, "pit_stops": 0,
                 "lap": 0, "compound": "soft", "n": n,
                 "speed_mps": speed, "heading_error": heading,
                 "yaw_rate": yaw, "front_sliding": slide,
                 "rear_sliding": slide, "steer": 0., "ers_soc_mj": 3.},
        "preview": {"rows": [
            [15. * i, curvature, 0., width, width, 1]
            for i in range(1, 9)]},
        "rivals": ([{"seat": 2, "status": "racing", "gap_m": 18.,
                    "dn": .4, "speed_mps": 15.}] if rival else []),
    }


class SoloPaceTests(unittest.TestCase):
    def setUp(self):
        agent.SOLO_PACE["enabled"] = True
        agent.init({})
        v46.init({})

    def compare(self, obs):
        old = v46.act(obs)
        new = agent.act(obs)
        self.assertEqual(set(new), set(old))
        for key in old:
            if key not in ("throttle", "brake"):
                self.assertEqual(new[key], old[key], key)
        self.assertLessEqual(
            new["throttle"] - old["throttle"],
            agent.SOLO_PACE["max_extra_throttle_vs_v46"] + 1e-10)
        self.assertGreaterEqual(
            new["brake"] - old["brake"],
            -agent.SOLO_PACE["max_brake_release_vs_v46"] - 1e-10)
        self.assertGreaterEqual(new["throttle"], 0.)
        self.assertLessEqual(new["throttle"], 1.)
        self.assertGreaterEqual(new["brake"], 0.)
        self.assertLessEqual(new["brake"], 1.)
        self.assertFalse(new["throttle"] > 0. and new["brake"] > 0.)
        return old, new

    def test_stable_dry_bend_changes_qualifying_longitudinal(self):
        o = observation(speed=28.)
        rows = agent._road_preview(o)
        self.assertGreater(
            agent._solo_pace_lift(o, rows, .08, 28., 0., 0.), 0.)
        old, new = self.compare(o)
        self.assertGreater(new["throttle"], old["throttle"])

    def test_stable_corner_brake_release_is_small(self):
        old, new = self.compare(observation(speed=30.))
        self.assertGreater(old["brake"], 0.)
        self.assertGreater(new["brake"], 0.)
        self.assertLess(new["brake"], old["brake"])

    def test_early_straight_approach_can_release_brake(self):
        o = observation(curvature=.001, speed=45.)
        o["preview"]["rows"] = [
            [15. * i, .001 if i <= 6 else .015, 0., 7.5, 7.5, 1]
            for i in range(1, 15)]
        lift = agent._solo_pace_lift(
            o, agent._road_preview(o), .08, 45., 0., 0.)
        self.assertGreater(lift, 0.)
        old, new = self.compare(o)
        self.assertGreater(old["brake"], 0.)
        self.assertLess(new["brake"], old["brake"])

    def test_no_future_bend_does_not_attack(self):
        o = observation(curvature=.001, speed=32.)
        o["preview"]["rows"] = [
            [15. * i, .001, 0., 7.5, 7.5, 1] for i in range(1, 15)]
        old, new = self.compare(o)
        self.assertEqual(old, new)

    def test_guarded_no_changes(self):
        cases = [
            {"wet": .75}, {"wet": 1.0}, {"slide": True},
            {"n": 2.0}, {"heading": .10}, {"yaw": .16},
            {"width": 3.0}, {"speed": 8.0},
            {"curvature": .07}, {"curvature": .0001},
            {"phase": "practice"}, {"pit": 1},
        ]
        for kw in cases:
            with self.subTest(kw=kw):
                self.setUp()
                old, new = self.compare(observation(**kw))
                self.assertEqual(old, new)

    def test_race_and_qualifying_both_can_benefit(self):
        for phase in ("race", "qualifying"):
            with self.subTest(phase=phase):
                self.setUp()
                old, new = self.compare(observation(phase=phase, speed=28.))
                self.assertGreater(new["throttle"], old["throttle"])

    def test_traffic_passing_steering_is_unchanged(self):
        o = observation(phase="race", rival=True, curvature=.001,
                        width=8., wet=.9, speed=25.)
        for _ in range(75):
            old, new = self.compare(o)
            self.assertEqual(old, new)
        self.assertIsNotNone(agent._passing_seat)
        self.assertEqual(agent._passing_seat, v46._passing_seat)

    def test_disable_feature_exactly_replays_v46(self):
        agent.SOLO_PACE["enabled"] = False
        for o in [observation(phase="qualifying"),
                  observation(phase="race", rival=True),
                  observation(wet=.75, slide=True),
                  observation(speed=42., n=1.5)]:
            for _ in range(20):
                self.assertEqual(v46.act(o), agent.act(o))

    def tearDown(self):
        agent.SOLO_PACE["enabled"] = True


if __name__ == "__main__":
    unittest.main()
