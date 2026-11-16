"""Build a parkland reference line from platform finishers (8fc top3)."""
import gzip
import json
import os
import sys
from collections import defaultdict

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, r"C:\Users\25934\AppData\Local\Temp\agx_racing_gpusim\agx_racing_gpusim\sim\ref")
import track as TR  # noqa: E402

MID = "8fc99b1b-644b-4a5e-b46c-ee5543d9a7b7"


def build():
    T = TR.Track("parkland")
    st = [json.loads(l) for l in open(os.path.join(ROOT, MID, "static.jsonl"), encoding="utf-8") if l.strip()]
    meta = st[0]["metadata"]; tl = float(meta["track"]["length_m"])
    ev = [json.loads(l) for l in open(os.path.join(ROOT, MID, "events.jsonl"), encoding="utf-8") if l.strip()]
    top = set()
    for e in ev:
        if e.get("kind") == "finished" and (e.get("payload") or {}).get("position") in (1, 2, 3):
            top.update(e.get("seats") or [])
    bins = defaultdict(list)
    with gzip.open(os.path.join(ROOT, MID, "frames.bin"), "rt", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r.get("phase") != "race":
                continue
            for c in r.get("cars", []):
                if c.get("seat") not in top or c.get("status") != "racing":
                    continue
                s, n, i = T.project(c["x"], c["y"])
                bins[int(round(s / 2.0)) * 2].append(n)
    s = np.arange(0, int(tl) + 2, 2, dtype=np.int32)
    n = np.zeros(len(s), np.float32)
    for k, vals in bins.items():
        j = int(k) // 2
        if 0 <= j < len(s):
            n[j] = float(np.median(vals))
    # smooth lightly
    for _ in range(3):
        n[1:-1] = (n[:-2] + 2 * n[1:-1] + n[2:]) / 4.0
    np.savez_compressed(os.path.join(ROOT, "training", "data", "parkland_line.npz"), s=s, n=n)
    json.dump({"points": int(len(bins)), "seats": sorted(top), "length_m": tl},
              open(os.path.join(ROOT, "training", "data", "parkland_line.json"), "w"), indent=1)
    print(json.dumps({"points": len(bins), "seats": sorted(top), "max_n": round(float(np.abs(n).max()), 2)}, indent=1))


if __name__ == "__main__":
    build()
