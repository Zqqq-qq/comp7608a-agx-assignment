import os
import unittest

import numpy as np

from bc_policy import BCPolicy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class BCPolicyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = BCPolicy()
        cls.sample = np.load(os.path.join(ROOT, "training", "bc_val_sample.npz"),
                             allow_pickle=True)

    def test_dry_actions_unchanged(self):
        obs = self.sample["obs"]
        fallback = {"throttle": 0.42, "brake": 0.03, "steer": -0.07,
                    "ers_mode": 2, "aero_mode": 1, "override": False,
                    "aid": False, "pit_request": False, "pit_compound": None}
        for i in range(len(obs)):
            for t in range(obs.shape[1]):
                out = self.p.apply(obs[i, t], fallback, wet=0.0)
                self.assertEqual(out, fallback)

    def test_all_dry_windows_unchanged(self):
        p = os.path.join(ROOT, "training", "data", "top3_windows.npz")
        if not os.path.exists(p):
            self.skipTest("top3 dataset not shipped in the code bundle")
        d = np.load(p, allow_pickle=True)
        obs, wet = d["obs"], d["wet"]
        fallback = {"throttle": 0.42, "brake": 0.03, "steer": -0.07,
                    "ers_mode": 2, "aero_mode": 1, "override": False,
                    "aid": False, "pit_request": False, "pit_compound": None}
        for i in np.where(wet == 0)[0]:
            out = self.p.apply(obs[i, 0], fallback, wet=0.0)
            self.assertEqual(out, fallback)

    def test_v8_steer_bounded_hybrid(self):
        obs = self.sample["obs"][0, 0]
        fallback = {"throttle": 0.2, "brake": 0.1, "steer": 0.2,
                    "ers_mode": 2, "aero_mode": 1, "override": True,
                    "aid": True, "pit_request": True, "pit_compound": "medium"}
        out = self.p.apply(obs, fallback, wet=0.7, steer_source="v8")
        self.assertEqual(out["steer"], fallback["steer"])
        self.assertEqual(out["ers_mode"], fallback["ers_mode"])
        self.assertEqual(out["pit_request"], fallback["pit_request"])

    def test_wet_changes_controls_only(self):
        obs = self.sample["obs"][0, 0]
        fallback = {"throttle": 0.2, "brake": 0.1, "steer": 0.05,
                    "ers_mode": 2, "aero_mode": 1, "override": True,
                    "aid": True, "pit_request": True, "pit_compound": "medium"}
        out = self.p.apply(obs, fallback, wet=0.7)
        self.assertEqual(out["ers_mode"], fallback["ers_mode"])
        self.assertEqual(out["aero_mode"], fallback["aero_mode"])
        self.assertEqual(out["override"], fallback["override"])
        self.assertEqual(out["pit_request"], fallback["pit_request"])
        self.assertEqual(out["pit_compound"], fallback["pit_compound"])
        self.assertTrue(0.0 <= out["throttle"] <= 1.0)
        self.assertTrue(0.0 <= out["brake"] <= 1.0)
        self.assertTrue(-1.0 <= out["steer"] <= 1.0)


if __name__ == "__main__":
    unittest.main()

