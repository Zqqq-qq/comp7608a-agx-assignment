import unittest

import numpy as np

from wall_model import WallDamageModel


class WallTest(unittest.TestCase):
    def test_crossover_damage(self):
        w = WallDamageModel("crossover")
        w._limits = (np.arange(0, 6000, 2), np.full(3000, 5.6), np.full(3000, -5.6))
        class S:
            s = 5484.0
            n = -6.5
        s = S()
        left, right = w.observe(s)
        self.assertTrue(w.damage)
        self.assertTrue(w.retired)
        self.assertEqual((left, right), (5.6, -5.6))

    def test_safe(self):
        w = WallDamageModel("crossover")
        class S:
            s = 5484.0
            n = 1.0
        w.observe(S())
        self.assertFalse(w.damage)

    def test_fallback_other_track(self):
        w = WallDamageModel("parkland")
        class S:
            s = 1000.0
            n = 5.0
        w.observe(S())
        self.assertFalse(w.damage)
        S.n = 6.0
        w.observe(S())
        self.assertTrue(w.damage)


if __name__ == "__main__":
    unittest.main()
