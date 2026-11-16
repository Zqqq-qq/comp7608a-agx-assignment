"""Import smoke test for gpu_runner without CUDA.

Stubs only the simulator modules (model/track/race); the real candidate
agent, BC policy, platform_features and obs2_adapter are imported normally.
This catches a commented-out/mis-escaped import line that a direct adapter
test would miss.
"""
import importlib
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)


class RunnerImportTest(unittest.TestCase):
    def test_runner_imports_adapter(self):
        from obs2_adapter import OBS2_NAMES
        old = {k: sys.modules.get(k) for k in ("model", "track", "race")}
        try:
            model = types.ModuleType("model"); model.STARTER_DESIGN = {}; model.Car = object
            track = types.ModuleType("track"); track.Track = object
            race = types.ModuleType("race"); race.RaceSim = object; race.OBS2_NAMES = OBS2_NAMES
            sys.modules.update({"model": model, "track": track, "race": race})
            sys.modules.pop("gpu_runner", None)
            g = importlib.import_module("gpu_runner")
            self.assertTrue(callable(g.obs2_to_platform))
            self.assertIn("obs2_adapter", g.obs2_to_platform.__module__)
        finally:
            sys.modules.pop("gpu_runner", None)
            for k, v in old.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v


if __name__ == "__main__":
    unittest.main()
