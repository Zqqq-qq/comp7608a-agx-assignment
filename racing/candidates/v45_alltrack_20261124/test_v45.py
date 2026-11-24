"""Pure action-contract checks; not a closed-loop simulator."""

import importlib.util
import math
from pathlib import Path
import unittest

import agent

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "frozen_v44_for_v45", ROOT / "v44_reference" / "agent_v44.py")
baseline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(baseline)


def observation(wet=0., curvature=.030, n=0., heading=0., yaw=0.,
                front=False, rear=False, pit=0, phase="qualifying",
                gap=None, dn=2.2, track="crossover"):
    rivals = [] if gap is None else [{
        "seat": 1, "gap_m": gap, "dn": dn,
        "speed_mps": 16., "lap": 0, "status": "racing"}]
    return {
        "track": track,
        "phase": phase,
        "weather": {"track_wetness": wet,
                    "condition": "wet" if wet >= .5 else "dry"},
        "self": {"status": "racing", "lap": 0, "pit_stops": 0,
                 "pit_state": pit, "compound": "soft", "s": 2000.,
                 "n": n, "speed_mps": 24., "heading_error": heading,
                 "yaw_rate": yaw, "steer": 0., "ers_soc_mj": 3.,
                 "front_sliding": front, "rear_sliding": rear},
        "preview": {"rows": [[15., curvature, 0., 7.0, 7.0],
                             [30., curvature * 1.1, 0., 7.0, 7.0],
                             [45., curvature * 1.2, 0., 7.0, 7.0]]},
        "rivals": rivals,
    }


class V45Tests(unittest.TestCase):
    def setUp(self):
        baseline.init({})
        agent.init({})

    def compare(self, obs):
        before = baseline.act(obs)
        after = agent.act(obs)
        self.assertEqual(set(before), set(after))
        for key in ("steer", "ers_mode", "aero_mode", "pit_request",
                    "pit_compound", "override", "aid"):
            self.assertEqual(before[key], after[key], key)
        for key in ("throttle", "brake", "steer"):
            self.assertTrue(math.isfinite(after[key]))
            self.assertLessEqual(abs(after[key]), 1.0000001)
        self.assertFalse(after["brake"] > 0. and after["throttle"] > 0.)
        self.assertLessEqual(after["throttle"] - before["throttle"], .120001)
        self.assertLessEqual(before["brake"] - after["brake"], .055001)
        return before, after

    def test_stable_dry_midcorner_has_bounded_lift(self):
        for track in ("parkland", "highland", "crossover"):
            with self.subTest(track=track):
                obs = observation(track=track)
                rows = agent._road_preview(obs)
                t44 = baseline._desired_speed(obs, rows, 0., 0., 24.)
                t45 = agent._desired_speed(obs, rows, 0., 0., 24.)
                self.assertGreater(t45, t44)
                self.assertLessEqual(t45 - t44,
                                     agent.CORNER_PILOT["max_extra_target_mps"])
                self.compare(obs)

    def test_unsafe_states_exactly_preserve_v44(self):
        cases = [
            {"wet": .8}, {"wet": 1.}, {"front": True}, {"rear": True},
            {"pit": 1}, {"n": 3.3}, {"heading": .1}, {"yaw": .24},
            {"curvature": .085}, {"phase": "practice"},
        ]
        for args in cases:
            with self.subTest(args=args):
                self.assertEqual(*self.compare(observation(**args)))

    def test_missing_signal_fails_closed(self):
        for key in ("front_sliding", "rear_sliding", "heading_error",
                    "yaw_rate", "pit_state"):
            obs = observation()
            del obs["self"][key]
            self.assertEqual(*self.compare(obs))

    def test_near_wall_preserves_action(self):
        obs = observation(n=2.2)
        for row in obs["preview"]["rows"]:
            row[3] = 4.9
            row[4] = 4.9
        self.assertEqual(*self.compare(obs))

    def test_close_same_lane_rival_is_not_relaxed(self):
        for kwargs in ({"gap": 9., "dn": 2.2},
                       {"gap": 25., "dn": 0.1},
                       {"gap": 25., "dn": 1.8},
                       {"gap": 25., "dn": 2.2, "wet": .8}):
            obs = observation(phase="race", curvature=.001, **kwargs)
            self.assertEqual(*self.compare(obs))

    def test_laterally_separated_long_range_rival(self):
        obs = observation(phase="race", curvature=.001,
                          gap=31., dn=2.2)
        rows = agent._road_preview(obs)
        t44 = baseline._longitudinal(obs, rows, 0., 24., 0., 0.)[2]
        t45 = agent._longitudinal(obs, rows, 0., 24., 0., 0.)[2]
        self.assertGreaterEqual(t45, t44)
        self.assertLessEqual(t45 - t44,
                             agent.TRAFFIC_PILOT["max_extra_target_mps"])
        self.compare(obs)

    def test_wet_race_pit_waiver_and_dry_stop(self):
        for wet in (0., .9):
            self.setUp()
            obs = observation(wet=wet, phase="race")
            obs["self"]["lap"] = 1
            before, after = self.compare(obs)
            self.assertEqual(before["pit_request"], after["pit_request"])
            self.assertEqual(after["pit_request"], wet == 0.)

    def test_wet_race_waiver_persists_after_track_dries(self):
        wet_race = observation(wet=.9, phase="race")
        wet_race["self"]["lap"] = 1
        self.assertEqual(*self.compare(wet_race))

        dry_again = observation(wet=.1, phase="race")
        dry_again["self"]["lap"] = 2
        before, after = self.compare(dry_again)
        self.assertFalse(before["pit_request"])
        self.assertFalse(after["pit_request"])

    def test_guard_does_not_use_track_identity(self):
        controls = []
        for track in ("parkland", "highland", "crossover"):
            self.setUp()
            _, result = self.compare(observation(track=track))
            controls.append(result)
        self.assertEqual(controls[0], controls[1])
        self.assertEqual(controls[1], controls[2])


if __name__ == "__main__":
    unittest.main()
