"""Build 5-second re-anchored windows from all public match frames.

For each of the 58 matches (46 wet + 12 dry), take the top-3 finishers
from events, read their race frames, and cut non-overlapping 5 s windows
at 30 Hz decisions (150 decisions/window). Each window stores the initial
observation, the action sequence, next observations and a progress reward.

The dataset is for behaviour cloning / offline RL only; no platform upload.
"""
import gzip
import json
import os
from collections import defaultdict

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "training", "data")
os.makedirs(DATA, exist_ok=True)

FEATURES = [
    "speed", "throttle", "brake", "steer", "n", "s_norm", "gear", "rpm",
    "ers_soc", "ers_mode", "aero_mode", "override",
    "t_fl", "t_fr", "t_rl", "t_rr",
    "w_fl", "w_fr", "w_rl", "w_rr",
    "fuel", "g_lat", "g_long", "wetness", "rain", "lap", "compound",
]

COMPOUND = {"soft": 0.0, "medium": 1.0, "hard": 2.0}


def _frame_path(mid, wet):
    sub = "wet_frames" if wet else "dry_frames"
    return os.path.join(ROOT, sub, mid, "frames.bin")


def _features(car, weather, track_len):
    return [
        float(car.get("speed_mps", 0.0)),
        float(car.get("throttle", 0.0)),
        float(car.get("brake", 0.0)),
        float(car.get("steer", 0.0)),
        float(car.get("n", 0.0)),
        float(car.get("s", 0.0)) / max(track_len, 1.0),
        float(car.get("gear", 1)) / 8.0,
        float(car.get("rpm", 0.0)) / 13000.0,
        float(car.get("ers_soc_mj", 0.0)) / 4.0,
        float(car.get("ers_mode", 1)) / 3.0,
        float(car.get("aero_mode", 0)),
        1.0 if car.get("override_active") else 0.0,
        *[float(x) / 120.0 for x in (car.get("tyre_temp_c") or [0, 0, 0, 0])[:4]],
        *[float(x) for x in (car.get("tyre_wear") or [0, 0, 0, 0])[:4]],
        float(car.get("fuel_kg", 0.0)) / 20.0,
        float(car.get("g_lat", 0.0)) / 5.0,
        float(car.get("g_long", 0.0)) / 5.0,
        float(weather.get("track_wetness", 0.0)),
        float(weather.get("rain_intensity", 0.0)),
        float(car.get("lap", 0)),
        COMPOUND.get(car.get("compound"), 0.0),
    ]


def _action(car):
    return [
        float(car.get("throttle", 0.0)),
        float(car.get("brake", 0.0)),
        float(car.get("steer", 0.0)),
        float(car.get("ers_mode", 1)) / 3.0,
        float(car.get("aero_mode", 0)),
        1.0 if car.get("override_active") else 0.0,
    ]


def build():
    ids = json.load(open(os.path.join(ROOT, "wet_match_ids.json"), encoding="utf-8"))
    all_rows = []
    for wet, mids in ((True, ids["wet"]), (False, ids["dry"])):
        for mid in mids:
            fp = _frame_path(mid, wet)
            sp = os.path.join(ROOT, "setup_matches", mid, "static.jsonl")
            ep = os.path.join(ROOT, "setup_matches", mid, "events.jsonl")
            if not (os.path.exists(fp) and os.path.exists(sp) and os.path.exists(ep)):
                continue
            st = [json.loads(l) for l in open(sp, encoding="utf-8") if l.strip()]
            meta = st[0]["metadata"]
            track = meta["track"]["id"]
            track_len = float(meta["track"]["length_m"])
            ev = [json.loads(l) for l in open(ep, encoding="utf-8") if l.strip()]
            top = set()
            for e in ev:
                if e.get("kind") == "finished":
                    p = e.get("payload") or {}
                    if p.get("position") in (1, 2, 3):
                        top.update(e.get("seats") or [])
            if not top:
                continue
            # per-seat decision frames
            seq = defaultdict(list)
            with gzip.open(fp, "rt", encoding="utf-8") as f:
                for line in f:
                    r = json.loads(line)
                    if r.get("phase") != "race":
                        continue
                    weather = r.get("weather") or {}
                    tick = int(r.get("tick", 0))
                    if tick % 2 != 0:
                        continue
                    for car in r.get("cars", []):
                        seat = car.get("seat")
                        if seat not in top:
                            continue
                        if car.get("status") != "racing":
                            continue
                        seq[seat].append((tick, r.get("time", 0.0), car, weather))
            for seat, rows in seq.items():
                if len(rows) < 152:
                    continue
                start = 0
                stride = 300  # 10 s at 30 Hz, 5 s window
                while start + 151 <= len(rows):
                    chunk = rows[start:start + 151]
                    obs = []
                    act = []
                    rew = []
                    ok = True
                    for i in range(150):
                        _, _, c, w = chunk[i]
                        _, _, nxt, _ = chunk[i + 1]
                        obs.append(_features(c, w, track_len))
                        act.append(_action(c))
                        s0 = float(c.get("s", 0.0))
                        s1 = float(nxt.get("s", 0.0))
                        ds = s1 - s0
                        if ds < -3000:
                            ds += track_len
                        off = 1.0 if abs(float(c.get("n", 0.0))) > 6.0 else 0.0
                        rew.append(ds / 50.0 - 0.5 * off)
                        if nxt.get("status") != "racing":
                            ok = False
                            break
                    if not ok:
                        break
                    obs.append(_features(chunk[-1][2], chunk[-1][3], track_len))
                    all_rows.append({
                        "mid": mid, "track": track, "wet": wet, "seat": int(seat),
                        "start_tick": int(chunk[0][0]),
                        "obs": np.asarray(obs, dtype=np.float32),
                        "act": np.asarray(act, dtype=np.float32),
                        "rew": np.asarray(rew, dtype=np.float32),
                    })
                    start += stride
    if not all_rows:
        raise SystemExit("no windows")
    max_t = 151
    n = len(all_rows)
    obs = np.zeros((n, max_t, len(FEATURES)), dtype=np.float32)
    act = np.zeros((n, max_t - 1, 6), dtype=np.float32)
    rew = np.zeros((n, max_t - 1), dtype=np.float32)
    track = np.empty(n, dtype=object)
    wet = np.zeros(n, dtype=np.int8)
    seat = np.zeros(n, dtype=np.int16)
    mid = np.empty(n, dtype=object)
    tick = np.zeros(n, dtype=np.int64)
    for i, r in enumerate(all_rows):
        obs[i] = r["obs"]
        act[i] = r["act"]
        rew[i] = r["rew"]
        track[i] = r["track"]
        wet[i] = int(r["wet"])
        seat[i] = r["seat"]
        mid[i] = r["mid"]
        tick[i] = r["start_tick"]
    out = os.path.join(DATA, "top3_windows.npz")
    np.savez_compressed(out, obs=obs, act=act, rew=rew, track=track, wet=wet,
                        seat=seat, mid=mid, start_tick=tick,
                        features=np.asarray(FEATURES, dtype=object))
    summary = {
        "windows": int(n),
        "features": FEATURES,
        "obs_shape": list(obs.shape),
        "act_shape": list(act.shape),
        "matches": len(set(mid.tolist())),
        "wet_windows": int(wet.sum()),
        "dry_windows": int((1 - wet).sum()),
        "tracks": {k: int(sum(1 for x in track if x == k)) for k in sorted(set(track.tolist()))},
        "window_seconds": 5.0,
        "decision_hz": 30.0,
        "source": "58 public matches, top3 finishers, frames; no private logs",
    }
    json.dump(summary, open(os.path.join(DATA, "top3_windows.json"), "w"), indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    build()
