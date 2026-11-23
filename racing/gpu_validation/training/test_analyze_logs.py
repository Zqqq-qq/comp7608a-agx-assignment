import json
import os
import tempfile
import unittest

from analyze_gpu_logs import load, nearest, summary


class AnalyzeLogsTest(unittest.TestCase):
    def test_load_bom_and_match(self):
        rows = [
            {"step": 0, "time_s": 0, "lap": 0, "status": 1, "s": 350, "n": -3,
             "speed": 50, "offtrack": False, "throttle": .8, "brake": 0, "steer": .1},
            {"step": 1, "time_s": .033, "lap": 0, "status": 1, "s": 363, "n": -7,
             "speed": 50, "offtrack": True, "throttle": .9, "brake": 0, "steer": .9},
        ]
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        os.close(fd)
        try:
            with open(path, "w", encoding="utf-8-sig") as f:
                for r in rows:
                    f.write(json.dumps(r) + "\n")
            loaded = load(path)
            self.assertEqual(len(loaded), 2)
            self.assertEqual(nearest(loaded, 363)["n"], -7)
            s = summary(loaded)
            self.assertTrue(s["first_offtrack"]["offtrack"])
            self.assertEqual(s["offtrack_count"], 1)
        finally:
            os.remove(path)


if __name__ == "__main__":
    unittest.main()
