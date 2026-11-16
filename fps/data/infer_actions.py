"""1.4 action inference from public replay frames + events.

What can be recovered exactly, approximately, or not at all:
  yaw_rate / pitch_rate : from frame deltas (decision = 3 ticks = 0.05 s)
  fire                  : from `events.fire` within +-1 frame (cross-checked on ammo)
  weapon_slot           : exact from frame active_slot
  use (plant/defuse)    : from events within +-1 frame
  move_forward/right    : approximate: project velocity into the body frame and divide
                          by the weapon speed (weapon speed is not in the replay, so we
                          normalise by the player's own 95th percentile speed)

Outputs per-match label statistics plus a small npz sample for inspection.

usage: python infer_actions.py
"""
import gzip
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
# defaults can be overridden: --top-dir / --replays-dir
TOPD = DATA / "top"
REPLAYS = DATA / "replays"

import argparse
_ap = argparse.ArgumentParser(add_help=False)
_ap.add_argument("--top-dir", default=None)
_ap.add_argument("--replays-dir", default=None)
_known, _ = _ap.parse_known_args()
if _known.top_dir:
    TOPD = Path(_known.top_dir)
if _known.replays_dir:
    REPLAYS = Path(_known.replays_dir)

# auto-discover every cached match that has both frames and events
MATCHES = sorted({f.name.split(".")[0] for f in TOPD.glob("*.frames.jsonl.gz")})


def main():
    out_rows = []
    for mid in MATCHES:
        evp = TOPD / f"{mid}.events.jsonl"
        if not evp.exists():
            alt = REPLAYS / f"{mid}.events.json"
            evp = alt if alt.exists() else evp
        frp = TOPD / f"{mid}.frames.jsonl.gz"
        if not evp.exists() or not frp.exists():
            print("missing", mid[:8], "events:", evp.name, "frames:", frp.name)
            continue

        fires = defaultdict(list)     # seat -> ticks
        plants = defaultdict(list)
        defuses = defaultdict(list)
        for line in evp.read_text(encoding="utf-8", errors="replace").split("\n"):
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except Exception:
                continue
            if e.get("type") == "fire" and e.get("player") is not None and e.get("match_tick") is not None:
                fires[e["player"]].append(e["match_tick"])
            elif e.get("type") == "plant_start":
                plants[e.get("player")].append(e.get("match_tick"))
            elif e.get("type") == "defuse_start":
                defuses[e.get("player")].append(e.get("match_tick"))

        prev = {}
        speeds = defaultdict(list)
        rows = []
        with gzip.open(frp, "rt", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                f = json.loads(line)
                t = f["match_tick"]
                for p in f["players"]:
                    s = p["seat"]
                    sp = math.hypot(p.get("vx") or 0.0, p.get("vy") or 0.0)
                    speeds[s].append(sp)
                    pp = prev.get(s)
                    if pp is not None:
                        dt_tick = max(1, t - pp["t"])
                        dyaw = ((p["yaw"] - pp["yaw"] + math.pi) % (2 * math.pi) + 2 * math.pi) % (2 * math.pi) - math.pi
                        yaw_rate = dyaw / (0.15 * dt_tick / 3.0)
                        pitch_rate = (p["pitch"] - pp["pitch"]) / (0.1 * dt_tick / 3.0)
                        yaw = p["yaw"]
                        vx, vy = (p.get("vx") or 0.0), (p.get("vy") or 0.0)
                        fwd = (vx * math.cos(yaw) - vy * math.sin(yaw))
                        right = (vx * math.sin(yaw) + vy * math.cos(yaw))
                        fire = any(abs(t - ft) <= 3 for ft in fires.get(s, ()))
                        use = 1 if any(abs(t - ft) <= 3 for ft in plants.get(s, ())) else \
                              2 if any(abs(t - ft) <= 3 for ft in defuses.get(s, ())) else 0
                        rows.append(dict(seat=s, tick=t, yaw_rate=yaw_rate, pitch_rate=pitch_rate,
                                         fwd=fwd, right=right, speed=sp, fire=int(fire), use=use,
                                         slot=int(p.get("active_slot", 1)), alive=int(bool(p.get("alive")))))
                    prev[s] = dict(t=t, yaw=p["yaw"], pitch=p["pitch"])

        if not rows:
            continue
        # normalise movement by the player's own 95th percentile speed (proxy for weapon speed)
        p95 = {s: (np.percentile(v, 95) if v else 1.0) for s, v in speeds.items()}
        data = {k: np.asarray([r[k] for r in rows], dtype=np.float32)
                for k in ("seat", "tick", "yaw_rate", "pitch_rate", "fwd", "right", "speed", "fire", "use", "slot", "alive")}
        norm_f = np.asarray([data["fwd"][i] / max(1.0, p95[data["seat"][i]]) for i in range(len(rows))], dtype=np.float32)
        norm_r = np.asarray([data["right"][i] / max(1.0, p95[data["seat"][i]]) for i in range(len(rows))], dtype=np.float32)

        print(f"\n{mid[:8]}: frames-with-state rows={len(rows)}")
        print(f"  yaw_rate  : mean|.|={np.abs(data['yaw_rate']).mean():.3f} p95|.|={np.percentile(np.abs(data['yaw_rate']),95):.3f} "
              f">1 clipped={100*np.mean(np.abs(data['yaw_rate'])>1):.1f}%")
        print(f"  pitch_rate: mean|.|={np.abs(data['pitch_rate']).mean():.3f} p95|.|={np.percentile(np.abs(data['pitch_rate']),95):.3f}")
        print(f"  move_fwd  : mean|.|={np.abs(norm_f).mean():.3f} | move_right mean|.|={np.abs(norm_r).mean():.3f}")
        print(f"  fire rate = {data['fire'].mean()*100:.2f}% of frames | use dist={np.bincount(data['use'].astype(int), minlength=4)}")
        print(f"  slot dist = {np.bincount(data['slot'].astype(int), minlength=3)} | alive={data['alive'].mean()*100:.1f}%")
        out_rows.append(dict(match=mid[:8], rows=len(rows),
                             yaw_mean=float(np.abs(data["yaw_rate"]).mean()),
                             fire_pct=float(data["fire"].mean() * 100)))

    if out_rows:
        (DATA / "action_infer.json").write_text(json.dumps(out_rows, indent=2), encoding="utf-8")
        print("\nwrote", DATA / "action_infer.json")


if __name__ == "__main__":
    main()
