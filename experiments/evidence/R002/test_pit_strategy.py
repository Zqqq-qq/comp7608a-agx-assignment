"""Unit tests for DryCompoundPit (no platform / simulator required)."""
import unittest

from pit_strategy import DryCompoundPit


def obs(phase="race", lap=2, compound="soft", stops=0, wet=0.0):
    return {
        "phase": phase,
        "self": {"lap": lap, "compound": compound, "pit_stops": stops},
        "weather": {"track_wetness": wet},
    }


class DryCompoundPitTest(unittest.TestCase):
    def test_qualifying_no_request(self):
        p = DryCompoundPit()
        self.assertEqual(p.decide(obs(phase="qualifying")), (False, None))

    def test_dry_early_no_request(self):
        p = DryCompoundPit()
        self.assertEqual(p.decide(obs(lap=0)), (False, None))

    def test_dry_lap2_requests_different_compound(self):
        p = DryCompoundPit()
        self.assertEqual(p.decide(obs(lap=2, compound="soft")), (True, "medium"))
        self.assertEqual(p.decide(obs(lap=2, compound="soft")), (True, "medium"))

    def test_wet_waives(self):
        p = DryCompoundPit()
        self.assertEqual(p.decide(obs(lap=2, wet=0.8)), (False, None))
        self.assertEqual(p.decide(obs(lap=3, wet=0.8)), (False, None))

    def test_after_two_compounds_done(self):
        p = DryCompoundPit()
        p.decide(obs(lap=2, compound="soft"))
        self.assertEqual(p.decide(obs(lap=3, compound="medium", stops=1)), (False, None))
        self.assertEqual(p.decide(obs(lap=4, compound="medium", stops=1)), (False, None))

    def test_hard_requests_medium(self):
        p = DryCompoundPit()
        self.assertEqual(p.decide(obs(lap=2, compound="hard")), (True, "medium"))


if __name__ == "__main__":
    unittest.main()
