import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "candidate_patch_v8"))
from obs2_adapter import IX, OBS2_NAMES, obs2_to_platform  # noqa: E402


def fake_obs():
    o = np.zeros(len(OBS2_NAMES), np.float32)
    vals = {
        "x": 10.0, "y": 20.0, "yaw": 0.1, "speed": 20.0, "vx": 20.0, "vy": 0.0,
        "yaw_rate": 0.0, "steer": 0.02, "n": 0.5, "s": 100.0, "gear": 3,
        "rpm": 6000.0, "soc": 2.0, "fuel": 9.0, "lap": 0, "pit_state": 0,
        "compound": 0.0, "status": 1.0, "pit_stops": 0, "position": 1.0,
        "ts0": 80.0, "ts1": 80.0, "ts2": 80.0, "ts3": 80.0,
        "wear0": 0.0, "wear1": 0.0, "wear2": 0.0, "wear3": 0.0,
        "disc0": 400.0, "disc1": 400.0, "disc2": 400.0, "disc3": 400.0,
        "pu_t": 80.0, "brake_force_max": 56000.0, "effective_mass": 800.0,
        "drag": 10.0, "rolling_resistance": 100.0, "downforce": 200.0,
        "drive_force0": 1000.0, "drive_force1": 1200.0,
        "drive_force2": 1400.0, "drive_force3": 1600.0,
        "rh_f_mm": 40.0, "rh_r_mm": 75.0, "heading_error": 0.0,
        "g_lat": 0.0, "g_long": 0.0,
    }
    for k, v in vals.items():
        o[IX[k]] = v
    for k in range(1, 25):
        o[IX["pv%d_curv" % k]] = 0.01
        o[IX["pv%d_grade" % k]] = 0.0
        o[IX["pv%d_wl" % k]] = 4.0
        o[IX["pv%d_wr" % k]] = 4.0
        o[IX["pv%d_zone" % k]] = 0.0
    return o


class AdapterTest(unittest.TestCase):
    def test_fields_and_tick(self):
        o = fake_obs()
        p0 = obs2_to_platform(o, 5795.843, 0.7, tick=0, track_id="parkland")
        p1 = obs2_to_platform(o, 5795.843, 0.7, tick=248, track_id="parkland")
        self.assertEqual(p0["tick"], 0)
        self.assertEqual(p1["tick"], 248)
        self.assertEqual(p1["decision"], 248)
        self.assertEqual(len(p1["preview"]["rows"]), 24)
        self.assertEqual(p1["preview"]["columns"],
                         ["distance_m", "curvature_1pm", "grade",
                          "half_width_left_m", "half_width_right_m", "aero_zone"])
        self.assertEqual(p1["self"]["aid_zone"], None)
        self.assertFalse(p1["self"]["aid_available"])
        self.assertFalse(p1["self"]["override_available"])
        self.assertEqual(p1["self"]["compound"], "soft")
        self.assertEqual(p1["track_id"], "parkland")

    def test_previous_action_fills_controls(self):
        p = obs2_to_platform(fake_obs(), 5795.843, 0.7, tick=4, track_id="parkland",
                             prev_action={"throttle": 0.7, "brake": 0.1,
                                          "ers_mode": 2, "aero_mode": 1, "override": True})
        self.assertAlmostEqual(p["self"]["throttle"], 0.7)
        self.assertAlmostEqual(p["self"]["brake"], 0.1)
        self.assertEqual(p["self"]["ers_mode"], 2)
        self.assertEqual(p["self"]["aero_mode"], 1)
        self.assertTrue(p["self"]["override_active"])
        from platform_features import platform_to_features
        f = platform_to_features(p, 5795.843)
        self.assertAlmostEqual(float(f[1]), 0.7)
        self.assertAlmostEqual(float(f[2]), 0.1)

    def test_v8_start_not_full_lock(self):
        o = fake_obs()
        o[IX["s"]] = 5794.93
        o[IX["n"]] = -3.5
        o[IX["speed"]] = 0.0
        import agent as v8_agent
        v8_agent.init(dict(weights_dir=os.path.join(HERE, "..", "candidate_patch_v8"),
                           seat=1, contract_id="rsi-racing-4.4", role="driver", seed=0))
        obs = obs2_to_platform(o, 5795.843, 0.765167, tick=0, track_id="parkland")
        a = v8_agent.act(obs)
        self.assertLess(abs(a["steer"]), 0.5,
                        "default Parkland guard must not produce a full-lock start")

    def test_v8_first_step(self):
        import agent as v8_agent
        v8_agent.init(dict(weights_dir=os.path.join(HERE, "..", "candidate_patch_v8"),
                           seat=0, contract_id="rsi-racing-4.4", role="driver", seed=0))
        obs = obs2_to_platform(fake_obs(), 5795.843, 0.7, tick=0, track_id="parkland")
        a = v8_agent.act(obs)
        for k in ("throttle", "brake", "steer", "ers_mode", "aero_mode", "override"):
            self.assertIn(k, a)
        self.assertGreaterEqual(a["throttle"], 0.0)
        self.assertLessEqual(a["throttle"], 1.0)


if __name__ == "__main__":
    unittest.main()
