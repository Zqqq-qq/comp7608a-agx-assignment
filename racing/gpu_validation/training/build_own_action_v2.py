"""Rebuild own applied_action windows with provenance metadata."""
import hashlib
import json
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "training", "data")
import sys
sys.path.insert(0, os.path.join(ROOT, "training"))
from adapter import platform_to_sim  # noqa: E402
from build_dataset import FEATURES, _features  # noqa: E402

LOG_IDS = [
    d for d in os.listdir(ROOT)
    if os.path.exists(os.path.join(ROOT, d, "training.jsonl"))
    and os.path.exists(os.path.join(ROOT, d, "static.jsonl"))
]


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    rows = []
    sources = {}
    for mid in sorted(LOG_IDS):
        d = os.path.join(ROOT, mid)
        st = [json.loads(l) for l in open(os.path.join(d, "static.jsonl"), encoding="utf-8-sig") if l.strip()]
        meta = st[0]["metadata"]; track = meta["track"]["id"]; tl = float(meta["track"]["length_m"])
        ep = os.path.join(d, "training.jsonl")
        sources[mid] = {"track": track, "training_sha256": sha(ep)}
        race = []
        for line in open(ep, encoding="utf-8"):
            x = json.loads(line); o = x.get("observation") or {}
            if o.get("phase") == "race" and (x.get("applied_action") or {}):
                race.append((x, o))
        if len(race) < 151:
            continue
        start = 0
        while start + 151 <= len(race):
            chunk = race[start:start + 151]
            obs = []; act = []; rew = []
            for i in range(150):
                x, o = chunk[i]; _, nxt = chunk[i + 1]
                car = o.get("self") or {}; w = o.get("weather") or {}
                obs.append(_features(car, w, tl))
                sim, _, _ = platform_to_sim(x.get("applied_action") or {})
                act.append([sim["throttle"], sim["brake"], sim["steer"],
                            sim["ers_mode"] / 3.0, sim["aero_mode"], float(sim["override"])])
                s0 = float(car.get("s", 0)); s1 = float((nxt.get("self") or {}).get("s", s0)); ds = s1 - s0
                if ds < -3000: ds += tl
                rew.append(ds / 50.0)
            _, last = chunk[-1]
            obs.append(_features(last.get("self") or {}, last.get("weather") or {}, tl))
            rows.append((np.asarray(obs, np.float32), np.asarray(act, np.float32),
                         np.asarray(rew, np.float32), mid, int(chunk[0][1].get("seat", -1)),
                         int(start), int(chunk[0][0].get("tick", -1))))
            start += 300
    n = len(rows)
    obs = np.zeros((n, 151, len(FEATURES)), np.float32)
    act = np.zeros((n, 150, 6), np.float32)
    rew = np.zeros((n, 150), np.float32)
    mid = np.empty(n, object); seat = np.zeros(n, np.int16)
    start_row = np.zeros(n, np.int32); start_tick = np.zeros(n, np.int64)
    for i, (o, a, r, m, s, sr, stt) in enumerate(rows):
        obs[i] = o; act[i] = a; rew[i] = r; mid[i] = m; seat[i] = s; start_row[i] = sr; start_tick[i] = stt
    out = os.path.join(DATA, "own_action_windows_v2.npz")
    np.savez_compressed(out, obs=obs, act=act, rew=rew, mid=mid, seat=seat,
                        start_row=start_row, start_tick=start_tick,
                        features=np.asarray(FEATURES, object))
    report = {"windows": n, "matches": len(sources), "sources": sources,
              "sha256": sha(out), "action_source": "training.jsonl.applied_action",
              "note": "obs state controls are not action labels"}
    json.dump(report, open(os.path.join(DATA, "own_action_windows_v2.json"), "w"), indent=1)
    print(json.dumps({k: report[k] for k in ("windows", "matches", "sha256")}, indent=1))


if __name__ == "__main__":
    main()
