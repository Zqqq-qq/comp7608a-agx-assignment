"""Learn parkland/highland/crossover wall limits from all platform frames.

Only racing -> retired transitions count as wall/damage evidence. For each
2 m bin keep the most inboard damage n on each side, 0.8 m clearance.
Otherwise fall back to track width - 0.4 m.
"""
import gzip
import json
import os
import sys
from collections import defaultdict

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, r"C:\Users\25934\AppData\Local\Temp\agx_racing_gpusim\agx_racing_gpusim\sim\ref")
import track as TR  # noqa: E402

DATA = os.path.join(ROOT, "training", "data")
MARGIN = 0.8


def paths():
    out = []
    for sub in ("wet_frames", "dry_frames"):
        base = os.path.join(ROOT, sub)
        if not os.path.isdir(base):
            continue
        for mid in os.listdir(base):
            fp = os.path.join(base, mid, "frames.bin")
            sp = os.path.join(ROOT, "setup_matches", mid, "static.jsonl")
            if os.path.exists(fp) and os.path.exists(sp):
                out.append((mid, fp, sp))
    for mid in os.listdir(ROOT):
        fp = os.path.join(ROOT, mid, "frames.bin")
        sp = os.path.join(ROOT, mid, "static.jsonl")
        if os.path.exists(fp) and os.path.exists(sp):
            out.append((mid, fp, sp))
    seen = set(); uniq = []
    for x in out:
        if x[0] in seen:
            continue
        seen.add(x[0]); uniq.append(x)
    return uniq


def build():
    tracks = defaultdict(lambda: {"left": defaultdict(list), "right": defaultdict(list), "len": 0.0})
    allp = paths()
    print("frames", len(allp), flush=True)
    for n, (mid, fp, sp) in enumerate(allp, 1):
        st = [json.loads(l) for l in open(sp, encoding="utf-8") if l.strip()]
        meta = st[0]["metadata"]; tid = meta["track"]["id"]
        tracks[tid]["len"] = max(tracks[tid]["len"], float(meta["track"]["length_m"]))
        T = TR.Track(tid); prev = {}
        with gzip.open(fp, "rt", encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                for c in r.get("cars", []):
                    seat = c.get("seat"); status = c.get("status")
                    s, nn, i = T.project(c["x"], c["y"])
                    p = prev.get(seat)
                    if p is not None and p[0] == "racing" and status == "retired":
                        key = round(p[1] / 2) * 2
                        if p[2] > 0:
                            tracks[tid]["left"][key].append(p[2])
                        elif p[2] < 0:
                            tracks[tid]["right"][key].append(p[2])
                    prev[seat] = (status, s, nn)
        if n % 5 == 0:
            print("done", n, mid[:8], flush=True)
    arrays = {}
    summary = {}
    for tid, d in tracks.items():
        L = int(d["len"]) if d["len"] else 6000
        s = np.arange(0, L + 2, 2, dtype=np.int32)
        left = np.full(len(s), 5.6, np.float32)
        right = np.full(len(s), -5.6, np.float32)
        T = TR.Track(tid)
        # width fallback: sample each s by nearest node
        for i, sv in enumerate(s):
            try:
                idx = T.idx_near(*T.s2xy(sv))
                left[i] = min(5.6, float(T.wl[idx]) - 0.4)
                right[i] = max(-5.6, -float(T.wr[idx]) + 0.4)
            except Exception:
                pass
        for k, vals in d["left"].items():
            if 0 <= k // 2 < len(s):
                left[k // 2] = min(vals) - MARGIN
        for k, vals in d["right"].items():
            if 0 <= k // 2 < len(s):
                right[k // 2] = max(vals) + MARGIN
        arrays[f"{tid}_s"] = s
        arrays[f"{tid}_left"] = left
        arrays[f"{tid}_right"] = right
        summary[tid] = {"left_points": len(d["left"]), "right_points": len(d["right"])}
    np.savez_compressed(os.path.join(DATA, "wall_limits_all.npz"), **arrays)
    json.dump({"tracks": summary, "margin_m": MARGIN, "matches": len(allp)},
              open(os.path.join(DATA, "wall_limits_all.json"), "w"), indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    build()
