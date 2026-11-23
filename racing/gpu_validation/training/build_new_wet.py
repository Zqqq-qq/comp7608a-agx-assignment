"""Build wet-only 5s windows from new top3/4-lap matches."""
import gzip
import json
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "training", "data")
MATCHES = [
    "0f001959-cad2-446a-95ab-aebbe655bd87",
    "6b4b3aed-f84e-4d88-878a-ce5499841a86",
]
FEATURES = [
    "speed", "throttle", "brake", "steer", "n", "s_norm", "gear", "rpm",
    "ers_soc", "ers_mode", "aero_mode", "override",
    "t_fl", "t_fr", "t_rl", "t_rr", "w_fl", "w_fr", "w_rl", "w_rr",
    "fuel", "g_lat", "g_long", "wetness", "rain", "lap", "compound",
]


def feat(car, w, tl):
    return [
        float(car.get("speed_mps", 0)), float(car.get("throttle", 0)),
        float(car.get("brake", 0)), float(car.get("steer", 0)),
        float(car.get("n", 0)), float(car.get("s", 0)) / tl,
        float(car.get("gear", 1)) / 8, float(car.get("rpm", 0)) / 13000,
        float(car.get("ers_soc_mj", 0)) / 4, float(car.get("ers_mode", 1)) / 3,
        float(car.get("aero_mode", 0)), 1.0 if car.get("override_active") else 0,
        *[float(x) / 120 for x in (car.get("tyre_temp_c") or [0, 0, 0, 0])[:4]],
        *[float(x) for x in (car.get("tyre_wear") or [0, 0, 0, 0])[:4]],
        float(car.get("fuel_kg", 0)) / 20, float(car.get("g_lat", 0)) / 5,
        float(car.get("g_long", 0)) / 5, float(w.get("track_wetness", 0)),
        float(w.get("rain_intensity", 0)), float(car.get("lap", 0)),
        {"soft": 0, "medium": 1, "hard": 2}.get(car.get("compound"), 0),
    ]


def act(car):
    return [float(car.get("throttle", 0)), float(car.get("brake", 0)),
            float(car.get("steer", 0)), float(car.get("ers_mode", 1)) / 3,
            float(car.get("aero_mode", 0)), 1.0 if car.get("override_active") else 0]


def main():
    rows = []
    for mid in MATCHES:
        d = os.path.join(ROOT, mid)
        st = [json.loads(l) for l in open(os.path.join(d, "static.jsonl"), encoding="utf-8-sig") if l.strip()]
        meta = st[0]["metadata"]; tl = float(meta["track"]["length_m"])
        ev = [json.loads(l) for l in open(os.path.join(d, "events.jsonl"), encoding="utf-8-sig") if l.strip()]
        top = set()
        for e in ev:
            p = e.get("payload") or {}
            if e.get("kind") == "finished" and p.get("position") in (1, 2, 3) and p.get("lap") == 4:
                top.update(e.get("seats") or [])
        seq = {}
        with gzip.open(os.path.join(d, "frames.bin"), "rt", encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                if r.get("phase") != "race":
                    continue
                w = r.get("weather") or {}
                if float(w.get("track_wetness", 0)) < 0.5:
                    continue
                for car in r.get("cars", []):
                    if car.get("seat") in top and car.get("status") == "racing":
                        seq.setdefault(car["seat"], []).append((r.get("tick"), car, w))
        for seat, data in seq.items():
            if len(data) < 151:
                continue
            start = 0
            while start + 151 <= len(data):
                chunk = data[start:start + 151]
                obs = [feat(c, w, tl) for _, c, w in chunk]
                a = [act(c) for _, c, _ in chunk[:150]]
                rew = []
                for i in range(150):
                    s0 = float(chunk[i][1].get("s", 0)); s1 = float(chunk[i + 1][1].get("s", 0)); ds = s1 - s0
                    if ds < -3000: ds += tl
                    rew.append(ds / 50)
                rows.append((np.asarray(obs, np.float32), np.asarray(a, np.float32),
                             np.asarray(rew, np.float32), mid, meta["track"]["id"], seat))
                start += 300
    n = len(rows)
    obs = np.zeros((n, 151, len(FEATURES)), np.float32)
    act_ = np.zeros((n, 150, 6), np.float32)
    rew = np.zeros((n, 150), np.float32)
    mids = np.empty(n, object); tracks = np.empty(n, object); seats = np.zeros(n, np.int16)
    for i, (o, a, r, m, t, s) in enumerate(rows):
        obs[i] = o; act_[i] = a; rew[i] = r; mids[i] = m; tracks[i] = t; seats[i] = s
    np.savez_compressed(os.path.join(DATA, "new_wet_windows.npz"), obs=obs, act=act_, rew=rew,
                        mid=mids, track=tracks, seat=seats, features=np.asarray(FEATURES, object))
    json.dump({"windows": n, "matches": len(set(mids.tolist())),
               "tracks": sorted(set(tracks.tolist())), "features": FEATURES},
              open(os.path.join(DATA, "new_wet_windows.json"), "w"), indent=1)
    print(json.dumps({"windows": n, "matches": len(set(mids.tolist())),
                      "tracks": sorted(set(tracks.tolist()))}, indent=1))


if __name__ == "__main__":
    main()
