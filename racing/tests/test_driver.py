"""Synthetic decision checks, not simulator, physics, budget or race tests."""
import copy
import math
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent import Driver
from pdf_driver import plan_speed


def observation():
    return {
        'tick': 0, 'phase': 'race', 'laps_total': 4,
        'weather': {'track_wetness': 0.0},
        'preview': {'rows': [[i * 10.0, 0.0, 0.0, 6.0, 6.0] for i in range(20)]},
        'rivals': [],
        'self': {'n': 0.0, 'heading_error': 0.0, 'speed_mps': 20.0,
                 'fuel_kg': 60.0, 'tyre_wear': [0.0] * 4,
                 'tyre_temp_c': [90.0] * 4, 'pit_state': None,
                 'pit_stops': 0, 'lap': 0, 'compound': 'soft', 'ers_soc_mj': 2.0},
    }


class DecisionChecks(unittest.TestCase):
    def test_reaction_reserve_reduces_approach_speed(self):
        o = observation()
        o['preview']['rows'][8][1] = 0.1
        self.assertLess(Driver.speed_target(o), plan_speed(o))

    def test_reads_corner_beyond_twelve_rows(self):
        o = observation()
        o['preview']['rows'] = [[i, 0.0, 0, 6, 6] for i in range(20)]
        o['preview']['rows'][15][1] = 0.2
        self.assertLess(Driver.speed_target(o), plan_speed(o))

    def test_wet_or_worn_grip_does_not_increase_target(self):
        dry = observation()
        dry['preview']['rows'][0][1] = 0.05
        wet, worn = copy.deepcopy(dry), copy.deepcopy(dry)
        wet['weather']['track_wetness'] = 0.8
        worn['self']['tyre_wear'] = [0.8] * 4
        self.assertLess(Driver.speed_target(wet), Driver.speed_target(dry))
        self.assertLess(Driver.speed_target(worn), Driver.speed_target(dry))

    def test_passing_commitment_survives_rival_reordering(self):
        d, o = Driver(), observation()
        a = dict(seat=1, status='racing', gap_m=20, dn=0, speed_mps=15)
        b = dict(seat=2, status='racing', gap_m=25, dn=0, speed_mps=15)
        o['rivals'] = [a, b]
        d.act(o)
        side = d.pass_side
        b['gap_m'] = 19
        o['rivals'] = [b, a]
        o['tick'] = 2
        d.act(o)
        self.assertEqual(d.pass_seat, 1)
        self.assertEqual(d.pass_side, side)

    def test_close_front_brakes_even_during_pass(self):
        d, o = Driver(), observation()
        r = dict(seat=1, status='racing', gap_m=20, dn=0, speed_mps=5)
        o['rivals'] = [r]
        d.act(o)
        r['gap_m'], o['tick'] = 8, 2
        action = d.act(o)
        self.assertLessEqual(d.diagnostic['target'], 3)
        self.assertGreater(action['brake'], 0)
        self.assertEqual(action['throttle'], 0)

    def test_occupied_corridor_aborts_commitment(self):
        d, o = Driver(), observation()
        o['rivals'] = [dict(seat=1, status='racing', gap_m=20, dn=0, speed_mps=10)]
        for tick in range(0, 20, 2):
            o['tick'] = tick
            d.act(o)
        o['rivals'].append(dict(seat=2, status='racing', gap_m=0,
                                dn=d.pass_side, speed_mps=20))
        o['tick'] = 20
        d.act(o)
        self.assertIsNone(d.pass_seat)
        self.assertEqual(d.pass_side, 0)

    def test_recovery_requires_sustained_stability(self):
        d, o = Driver(), observation()
        o['self']['heading_error'] = 0.4
        d.act(o)
        self.assertTrue(d.recovering)
        o['self']['heading_error'] = 0.0
        for tick in range(2, 20, 2):
            o['tick'] = tick
            d.act(o)
        self.assertTrue(d.recovering)
        for tick in range(20, 40, 2):
            o['tick'] = tick
            d.act(o)
        self.assertFalse(d.recovering)

    def test_phase_change_resets_memory(self):
        d, o = Driver(), observation()
        d.act(o)
        d.offset, d.pass_seat, d.pass_side = 2, 1, 2.5
        o['phase'], o['tick'] = 'qualifying', 0
        d.act(o)
        self.assertEqual(d.offset, 0)
        self.assertIsNone(d.pass_seat)

    def test_action_ranges_over_synthetic_sequence(self):
        d, o, rng = Driver(), observation(), random.Random(123)
        for i in range(200):
            o['tick'] = i * 2
            o['self']['n'] = rng.uniform(-4, 4)
            o['self']['heading_error'] = rng.uniform(-1, 1)
            o['self']['speed_mps'] = rng.uniform(0, 60)
            o['weather']['track_wetness'] = rng.random()
            for row in o['preview']['rows']:
                row[1] = rng.uniform(-0.05, 0.05)
            a = d.act(o)
            for key in ('throttle', 'brake', 'steer'):
                self.assertTrue(math.isfinite(a[key]))
            self.assertTrue(0 <= a['throttle'] <= 1)
            self.assertTrue(0 <= a['brake'] <= 1)
            self.assertTrue(-1 <= a['steer'] <= 1)
            self.assertFalse(a['throttle'] > 0 and a['brake'] > 0)


if __name__ == '__main__':
    unittest.main()
