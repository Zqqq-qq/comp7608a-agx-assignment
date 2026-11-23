import unittest

from adapter import PLATFORM_KEYS, SIM_KEYS, platform_to_sim, sim_to_platform


class AdapterTest(unittest.TestCase):
    def test_platform_roundtrip(self):
        p = {"throttle": 0.7, "brake": 0.1, "steer": -0.3, "ers_mode": 3,
             "aero_mode": 1, "override": True, "aid": False,
             "pit_request": True, "pit_compound": "medium"}
        sim, pit, compound = platform_to_sim(p)
        self.assertEqual(set(sim), set(SIM_KEYS))
        self.assertTrue(pit)
        self.assertEqual(compound, "medium")
        q = sim_to_platform(sim, pit, compound)
        self.assertEqual(set(q), set(PLATFORM_KEYS))
        self.assertAlmostEqual(q["throttle"], p["throttle"])
        self.assertAlmostEqual(q["brake"], p["brake"])
        self.assertAlmostEqual(q["steer"], p["steer"])
        self.assertEqual(q["ers_mode"], 3)
        self.assertEqual(q["aero_mode"], 1)
        self.assertTrue(q["override"])
        self.assertTrue(q["pit_request"])
        self.assertEqual(q["pit_compound"], "medium")

    def test_aid_becomes_override(self):
        sim, _, _ = platform_to_sim({"aid": True, "ers_mode": 1})
        self.assertTrue(sim["override"])

    def test_clip(self):
        sim, _, _ = platform_to_sim({"throttle": 2.0, "brake": -1.0, "steer": 5.0})
        self.assertEqual(sim["throttle"], 1.0)
        self.assertEqual(sim["brake"], 0.0)
        self.assertEqual(sim["steer"], 1.0)

    def test_invalid_modes(self):
        with self.assertRaises(ValueError):
            platform_to_sim({"ers_mode": 4})
        with self.assertRaises(ValueError):
            platform_to_sim({"aero_mode": 2})
        with self.assertRaises(ValueError):
            platform_to_sim({"pit_compound": "wet"})


if __name__ == "__main__":
    unittest.main()
