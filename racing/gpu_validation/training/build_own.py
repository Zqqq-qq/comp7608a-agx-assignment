"""Build 5 s windows from the 20 own training logs (validation only)."""
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "training"))
from adapter import platform_to_sim  # noqa: E402
from build_dataset import FEATURES, _features, COMPOUND  # noqa: E402

DATA = os.path.join(ROOT, "training", "data")
os.makedirs(DATA, exist_ok=True)


def build():
    ids = [d for d in os.listdir(ROOT)
           if os.path.isdir(os.path.join(ROOT, d))
           and os.path.exists(os.path.join(ROOT, d, "training.jsonl"))
           and os.path.exists(os.path.join(ROOT, d, "static.jsonl"))]
    rows = []
    for mid in ids:
        d = os.path.join(ROOT, mid)
        st = [json.loads(l) for l in open(os.path.join(d, "static.jsonl"), encoding="utf-8") if l.strip()]
        meta = st[0]["metadata"]
        track = meta["track"]["id"]
        track_len = float(meta["track"]["length_m"])
        obs_rows = []
        with open(os.path.join(d, "training.jsonl"), encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                x = json.loads(line)
                if "observation" in x:
                    obs_rows.append(x)
        race = [r for r in obs_rows if r["observation"].get("phase") == "race"]
        if len(race) < 151:
            continue
        start = 0
        while start + 151 <= len(race):
            chunk = race[start:start + 151]
            obs = []
            act = []
            rew = []
            ok = True
            for i in range(150):
                o = chunk[i]["observation"]
                car = o.get("self") or {}
                weather = o.get("weather") or {}
                obs.append(_features(car, weather, track_len))
                a = chunk[i].get("applied_action") or chunk[i].get("action") or {}
                sim, _, _ = platform_to_sim(a)
                act.append([sim["throttle"], sim["brake"], sim["steer"],
                            sim["ers_mode"] / 3.0, sim["aero_mode"], float(sim["override"])])
                s0 = float(car.get("s", 0.0))
                s1 = float((chunk[i + 1].get("observation", {}).get("self") or {}).get("s", s0))
                ds = s1 - s0
                if ds < -3000:
                    ds += track_len
                rew.append(ds / 50.0)
            obs.append(_features((chunk[-1]["observation"].get("self") or {}),
                                 chunk[-1]["observation"].get("weather") or {}, track_len))
            rows.append({"mid": mid, "track": track, "obs": np.asarray(obs, np.float32),
                         "act": np.asarray(act, np.float32), "rew": np.asarray(rew, np.float32)})
            start += 300
    n = len(rows)
    obs = np.zeros((n, 151, len(FEATURES)), np.float32)
    act = np.zeros((n, 150, 6), np.float32)
    rew = np.zeros((n, 150), np.float32)
    for i, r in enumerate(rows):
        obs[i] = r["obs"]; act[i] = r["act"]; rew[i] = r["rew"]
    np.savez_compressed(os.path.join(DATA, "own_action_windows.npz"), obs=obs, act=act, rew=rew)
    summary = {"windows": int(n), "matches": len(ids),
               "source": "20 own training.jsonl; validation only",
               "features": FEATURES}
    json.dump(summary, open(os.path.join(DATA, "own_action_windows.json"), "w"), indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    build()

