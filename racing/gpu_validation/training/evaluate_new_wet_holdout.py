"""Evaluate current BC on the new wet matches; never trains on them."""
import hashlib
import json
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "training", "data")
from bc_policy import BCPolicy  # noqa: E402

NAMES = ["throttle", "brake", "steer"]


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    path = os.path.join(DATA, "new_wet_windows.npz")
    d = np.load(path, allow_pickle=True)
    obs, act, mid = d["obs"], d["act"], d["mid"]
    bc = BCPolicy()
    per = {}
    for m in sorted(set(mid.tolist())):
        ix = np.where(mid == m)[0]
        pred = []
        for i in ix:
            for t in range(150):
                pred.append(bc.predict(obs[i, t], start=False))
        p = np.asarray(pred)
        y = act[ix, :, :3].reshape(-1, 3)
        mae = np.abs(p - y).mean(0)
        per[m] = {"windows": int(len(ix)), "samples": int(len(y)),
                  "mae": {n: round(float(v), 5) for n, v in zip(NAMES, mae)}}
    allp = np.asarray([bc.predict(obs[i, t], start=False)
                       for i in range(len(obs)) for t in range(150)])
    ally = act[:, :, :3].reshape(-1, 3)
    mae = np.abs(allp - ally).mean(0)
    out = {
        "holdout_matches": sorted(per),
        "windows": int(len(obs)), "samples": int(len(ally)),
        "mae": {n: round(float(v), 5) for n, v in zip(NAMES, mae)},
        "per_match": per,
        "sha256": sha(path), "training": False,
    }
    json.dump(out, open(os.path.join(DATA, "new_wet_holdout_metrics.json"), "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
