"""V4.8 safety bounds and regression tests; not a physics simulator."""

import importlib.util
from pathlib import Path
import unittest

import agent


def frozen(name, filename):
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).resolve().parent / "v47_reference" / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


v47 = frozen("frozen_v47_v48_test", "agent_v47.py")


def observation(wet=0., speed=70., curvature=.0001, width=8.,
                n=0., heading=0., yaw=0., slide=False, pit=0,
                phase="qualifying", rivals=None):
    return {
        "phase": phase,
        "weather": {"track_wetness": wet, "condition": "dry"},
        "self": {"status": "racing", "pit_state": pit, "pit_stops": 0,
                 "lap": 0, "compound": "soft", "n": n,
                 "speed_mps": speed, "heading_error": heading,
                 "yaw_rate": yaw, "front_sliding": slide,
                 "rear_sliding": slide, "steer": 0., "ers_soc_mj": 3.},
        "preview": {"rows": [[15. * i, curvature, 0., width, width, 1]
                             for i in range(1, 25)]},
        "rivals": rivals or [],
    }


class V48Tests(unittest.TestCase):
    def setUp(self):
        agent.init({})
        v47.init({})

    def test_genuine_dry_straight_releases_brake(self):
        obs = observation()
        base = v47.act(obs)
        new = agent.act(obs)
        self.assertGreater(base["brake"], 0.)
        self.assertLess(new["brake"], base["brake"])
        self.assertEqual(new["steer"], base["steer"])
        self.assertLessEqual(base["brake"] - new["brake"], .075 + 1e-9)

    def test_wet_straight_attack(self):
        obs = observation(wet=.93, speed=55.)
        base = v47.act(obs)
        new = agent.act(obs)
        self.assertLess(new["brake"], base["brake"])
        self.assertLessEqual(base["brake"] - new["brake"], .075 + 1e-9)
        self.assertFalse(new["throttle"] and new["brake"])

    def test_qualifying_and_race(self):
        for phase in ("qualifying", "race"):
            with self.subTest(phase=phase):
                self.setUp()
                obs = observation(phase=phase)
                self.assertLess(agent.act(obs)["brake"], v47.act(obs)["brake"])

    def test_near_wall_slide_and_pit_cancel_straight_attack(self):
        for kw in ({"slide": True}, {"pit": 1}, {"width": 3.2},
                   {"n": 2.5}, {"heading": .08}, {"yaw": .20},
                   {"curvature": .012}, {"speed": 10.},
                   {"phase": "practice"}):
            with self.subTest(kw=kw):
                self.setUp()
                obs = observation(**kw)
                self.assertEqual(agent._straight_attack_lift(
                    obs, agent._road_preview(obs),
                    agent._weather(obs), obs["self"]["speed_mps"],
                    obs["self"]["n"], obs["self"]["heading_error"]), 0.)
                self.assertEqual(agent.act(obs), v47.act(obs))

    def test_overlapping_rival_cancels_straight_boost(self):
        obs = observation(phase="race", wet=.9, speed=55., rivals=[
            {"seat": 1, "status": "racing", "gap_m": 14.,
             "dn": .5, "speed_mps": 35.}])
        self.assertEqual(agent._straight_attack_lift(
            obs, agent._road_preview(obs), .9, 55., 0., 0.), 0.)

    def test_more_proactive_passing_window(self):
        obs = observation(phase="race", wet=.9, speed=25., rivals=[
            {"seat": 4, "status": "racing", "gap_m": 35.,
             "dn": .2, "speed_mps": 13.}])
        base = v47.act(obs)
        new = agent.act(obs)
        self.assertIsNone(v47._passing_seat)
        self.assertEqual(agent._passing_seat, 4)
        self.assertLessEqual(abs(new["steer"] - base["steer"]), .045 + 1e-9)

    def test_wet_pass_needs_real_separation_and_gap(self):
        obs = observation(phase="race", wet=.9, speed=30., n=2.2,
                          rivals=[{"seat": 4, "status": "racing",
                                   "gap_m": 28., "dn": 2.4,
                                   "speed_mps": 23.}])
        rows = agent._road_preview(obs)
        agent._passing_seat = 4
        agent._passing_goal_n = 2.85
        agent._passing_progress_n = 2.45
        self.assertGreater(
            agent._wet_passing_lift(obs, rows, .9, 30., 2.2, 0.), 0.)
        obs["rivals"][0]["gap_m"] = 11.
        self.assertEqual(
            agent._wet_passing_lift(obs, rows, .9, 30., 2.2, 0.), 0.)
        obs["rivals"][0]["gap_m"] = 28.
        obs["self"]["rear_sliding"] = True
        self.assertEqual(
            agent._wet_passing_lift(obs, rows, .9, 30., 2.2, 0.), 0.)

    def test_v47_exact_when_all_new_features_disabled(self):
        old_pass = dict(agent.PASSING)
        try:
            agent.PASSING.update(v47.PASSING)
            agent.STRAIGHT_ATTACK["enabled"] = False
            agent.WET_PASS_ATTACK["enabled"] = False
            for obs in (observation(), observation(wet=.9, speed=55.),
                        observation(speed=42., curvature=.015),
                        observation(phase="race", wet=.9, speed=25.,
                                    rivals=[{"seat": 4, "status": "racing",
                                             "gap_m": 18., "dn": .3,
                                             "speed_mps": 13.}])):
                self.setUp()
                for _ in range(12):
                    self.assertEqual(agent.act(obs), v47.act(obs))
        finally:
            agent.PASSING.update(old_pass)
            agent.STRAIGHT_ATTACK["enabled"] = True
            agent.WET_PASS_ATTACK["enabled"] = True


if __name__ == "__main__":
    unittest.main()
