"""Self-contained API and pit-policy tests (not a physics simulation)."""

import math
import unittest

import agent


def obs(lap=1, phase="race", wet=0.0, compound="soft", stops=0, state=0):
    return {
        "phase": phase,
        "weather": {"condition": "wet" if wet >= 0.5 else "dry", "track_wetness": wet},
        "self": {"status": "racing", "lap": lap, "s": 300.0, "n": 0.1,
                 "speed_mps": 35.0, "heading_error": 0.01, "yaw_rate": 0.0,
                 "steer": 0.0, "ers_soc_mj": 1.0, "compound": compound,
                 "pit_stops": stops, "pit_state": state},
        "preview": {"rows": [[15, 0.001, 0, 7, 7], [30, 0.001, 0, 7, 7]]},
        "rivals": [],
    }


class V31PitTests(unittest.TestCase):
    def setUp(self):
        agent.init({})

    def test_pit_only_after_first_lap_in_dry_race(self):
        self.assertFalse(agent.act(obs(lap=0))["pit_request"])
        self.assertFalse(agent.act(obs(phase="qualifying"))["pit_request"])
        action = agent.act(obs(lap=1))
        self.assertEqual((action["pit_request"], action["pit_compound"]),
                         (True, "medium"))

    def test_stop_confirmation_prevents_another_pit(self):
        self.assertFalse(agent.act(obs(stops=1, compound="medium"))["pit_request"])
        self.assertFalse(agent.act(obs(state=1))["pit_request"])
        self.assertEqual(agent.act(obs(compound="hard"))["pit_compound"], "soft")

    def test_wet_race_waiver_persists_after_drying(self):
        self.assertFalse(agent.act(obs(wet=.8))["pit_request"])
        self.assertFalse(agent.act(obs(wet=.1))["pit_request"])
        agent.init({})
        self.assertTrue(agent.act(obs(wet=.1))["pit_request"])

    def test_platform_action_contract(self):
        action = agent.act(obs())
        self.assertEqual(set(action), {
            "throttle", "brake", "steer", "ers_mode", "aero_mode",
            "override", "aid", "pit_request", "pit_compound",
        })
        for key in ("throttle", "brake", "steer"):
            self.assertTrue(math.isfinite(action[key]))
        self.assertFalse(action["throttle"] > 0 and action["brake"] > 0)


if __name__ == "__main__":
    unittest.main()
