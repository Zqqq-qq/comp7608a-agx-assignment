"""Runtime smoke test for gpu_runner.run() initialization order.

Uses fake RaceSim/track objects; no CUDA. Catches UnboundLocalError for
prev_action or speed before v8_agent.act().
"""
import importlib
import os
import sys
import types
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)


class RunnerSmokeTest(unittest.TestCase):
    def test_run_first_step_initialization(self):
        from obs2_adapter import IX, OBS2_NAMES
        old = {k: sys.modules.get(k) for k in ("model", "track", "race")}
        try:
            model = types.ModuleType("model"); model.STARTER_DESIGN = {}; model.Car = object
            track = types.ModuleType("track"); track.Track = object
            race = types.ModuleType("race"); race.RaceSim = object; race.OBS2_NAMES = OBS2_NAMES
            sys.modules.update({"model": model, "track": track, "race": race})
            sys.modules.pop("gpu_runner", None)
            g = importlib.import_module("gpu_runner")

            o = np.zeros(len(OBS2_NAMES), np.float32)
            o[IX["speed"]] = 0.0; o[IX["n"]] = -3.5; o[IX["s"]] = 5794.9
            o[IX["x"]] = 0.0; o[IX["y"]] = 0.0
            class T:
                L = 5795.843
                wl = [8.0] * 4000
                wr = [8.0] * 4000
                def project(self, x, y):
                    return 5794.9, -3.5, 0
            class Sim:
                def __init__(self):
                    self.host = {"act": np.zeros((1, 6), np.float32)}
                    self.rq = {"lap": [np.zeros(1, np.int32)], "status": [np.ones(1, np.int32)]}
                def race2_step(self, n=1): pass
                def race_step(self, n=2): pass
                def pull_race(self): pass
                def obs2(self): return o.reshape(1, -1)
            g.make_sim = lambda *a, **k: (T(), Sim(), 0.7)
            g.v8_agent.init = lambda *a, **k: None
            g.v8_agent.act = lambda obs: {"throttle": 0.6, "brake": 0.0, "steer": 0.1,
                                          "ers_mode": 1, "aero_mode": 0, "override": False}
            out = g.run("parkland", 0.7, "v8", max_decisions=2,
                        log_path=os.path.join(HERE, "_smoke_runner.jsonl"))
            self.assertEqual(out["steps"], 2)
            self.assertEqual(out["start_max_abs_steer"], 0.1)
            os.remove(os.path.join(HERE, "_smoke_runner.jsonl"))
        finally:
            sys.modules.pop("gpu_runner", None)
            for k, v in old.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v

    def test_four_lap_status2_is_not_retired(self):
        from obs2_adapter import IX, OBS2_NAMES
        old = {k: sys.modules.get(k) for k in ("model", "track", "race")}
        try:
            model = types.ModuleType("model"); model.STARTER_DESIGN = {}; model.Car = object
            track = types.ModuleType("track"); track.Track = object
            race = types.ModuleType("race"); race.RaceSim = object; race.OBS2_NAMES = OBS2_NAMES
            sys.modules.update({"model": model, "track": track, "race": race})
            sys.modules.pop("gpu_runner", None)
            g = importlib.import_module("gpu_runner")
            o = np.zeros(len(OBS2_NAMES), np.float32)
            o[IX["speed"]] = 50.0; o[IX["n"]] = 0.0; o[IX["s"]] = 0.0
            class T:
                L = 5795.843
                wl = [8.0] * 4000
                wr = [8.0] * 4000
                def project(self, x, y): return 0.0, 0.0, 0
            class Sim:
                def __init__(self):
                    self.host = {"act": np.zeros((1, 6), np.float32)}
                    self.rq = {"lap": [np.zeros(1, np.int32)], "status": [np.ones(1, np.int32)]}
                def race2_step(self, n=1): pass
                def race_step(self, n=2): pass
                def pull_race(self):
                    self.rq["lap"][0][0] = 4
                    self.rq["status"][0][0] = 2
                def obs2(self): return o.reshape(1, -1)
            g.make_sim = lambda *a, **k: (T(), Sim(), 0.7)
            g.v8_agent.init = lambda *a, **k: None
            g.v8_agent.act = lambda obs: {"throttle": .6, "brake": 0., "steer": .1,
                                          "ers_mode": 1, "aero_mode": 0, "override": False}
            out = g.run("parkland", 0.7, "v8", max_decisions=2,
                        log_path=os.path.join(HERE, "_smoke_4laps.jsonl"))
            self.assertTrue(out["finished"])
            self.assertEqual(out["laps"], 4)
            self.assertFalse(out["retired"])
            os.remove(os.path.join(HERE, "_smoke_4laps.jsonl"))
        finally:
            sys.modules.pop("gpu_runner", None)
            for k, v in old.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v


if __name__ == "__main__":
    unittest.main()
