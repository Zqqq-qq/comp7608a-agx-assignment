"""1.3 visibility calibration.

Ground truth: the platform's own `visible` list in our training.jsonl exports.
Reconstruction: all player positions from the public replay `frames` + the lab's
geometry (`Map.sight`), i.e. exactly the rule we would use to rebuild an observation.

Reports a confusion matrix over (decision, enemy) pairs plus a distance breakdown, so
we know whether rebuilding observations from replay is trustworthy enough for
imitation learning.

usage: python calibrate_vis.py
"""
import gzip
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = HERE.parent / "pr25new" / "tools" / "fpslab"

import argparse as _argparse
_cal = _argparse.ArgumentParser(add_help=False)
_cal.add_argument("--lab", default=None, help="path to tools/fpslab")
_cal.add_argument("--frames-dir", default=None, help="directory holding <match>.frames.jsonl.gz")
_cal.add_argument("--logs", default=None,
                  help="comma list of match_id:map:path/to/training.jsonl")
_known, _ = _cal.parse_known_args()
if _known.lab:
    LAB = Path(_known.lab)
sys.path.insert(0, str(LAB))
from fpslab.maps import Map  # noqa: E402
from fpslab.engine import body_parts  # noqa: E402

DATA = HERE.parent / "data"
TOPD = Path(_known.frames_dir) if _known.frames_dir else DATA / "top"

JOBS = [
    ("eef12662-79a4-4643-96bd-748562244562", "mirage", DATA / "training-eef12662.jsonl"),
    ("2d236000-14be-4034-a200-68498caf1773", "borgo", DATA / "training-2d236000.jsonl"),
]
if _known.logs:
    JOBS = []
    for item in _known.logs.split(","):
        mid, map_name, path = item.split(":")
        JOBS.append((mid, map_name, Path(path)))


def norm(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def frames_by_tick(path, keep_ticks):
    """Replay frames are sampled every 2-3 ticks (not aligned to decisions), so keep a
    compact copy of every frame and resolve each decision tick to the nearest frame."""
    import bisect
    ticks, rows = [], []
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            f = json.loads(line)
            t = f.get("match_tick")
            compact = {p["seat"]: (p["x"], p["y"], p["z"], p["team"], p.get("alive", True),
                                   p.get("crouch", False))
                       for p in f["players"]}
            ticks.append(t)
            rows.append(compact)
    out = {}
    for t in keep_ticks:
        i = bisect.bisect_left(ticks, t)
        best = None
        for j in (i - 1, i, i + 1):
            if 0 <= j < len(ticks):
                d = abs(ticks[j] - t)
                if best is None or d < best[0]:
                    best = (d, j)
        if best is not None and best[0] <= 2:
            out[t] = rows[best[1]]
    return out


def calibrate(mid, map_name, log_path):
    game_map = Map(map_name)
    # decisions: keep observation + platform visible seats
    decisions = []
    with log_path.open(encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            obs = row.get("observation")
            if not obs:
                continue
            me = obs.get("me") or {}
            if not me.get("alive") or obs.get("phase") != "live":
                continue
            vis = {e["seat"] for e in (obs.get("visible") or [])}
            decisions.append((obs["match_tick"], me, vis, obs.get("seat")))
    ticks = {d[0] for d in decisions}
    frames = frames_by_tick(TOPD / f"{mid}.frames.jsonl.gz", ticks)
    print(f"{mid[:8]} map={map_name}: decisions={len(decisions)} frames_matched={len(frames)}")

    cfg_view = 65.0
    fov = math.radians(120.0 / 2)
    tp = fp = fn = tn = 0
    by_band = {}
    for tick, me, truth, seat in decisions:
        players = frames.get(tick)
        if not players:
            continue
        my_team = None
        for s2, (x, y, z, team, alive, crouch) in players.items():
            if s2 == seat:
                my_team = team
                break
        if my_team is None:
            continue
        eye = [me["x"], me["y"], me["z"] + (0.95 if me.get("crouch") else 1.62)]
        for s2, (px, py, pz, pteam, palive, pcrouch) in players.items():
            if pteam == my_team or not palive:
                continue
            p = dict(seat=s2, x=px, y=py, z=pz, crouch=pcrouch)
            dx, dy = px - eye[0], py - eye[1]
            dist = math.hypot(dx, dy)
            pred = False
            if me.get("blind_ticks"):
                pred = False
            elif dist <= cfg_view and abs(norm(math.atan2(-dy, dx) - me["yaw"])) <= fov:
                for _name, z, _r in body_parts(p):
                    if abs(math.atan2(z - eye[2], max(0.001, dist)) - me["pitch"]) >= fov:
                        continue
                    if game_map.sight(eye, [p["x"], p["y"], z]):
                        pred = True
                        break
            got = s2 in truth
            band = "0-10" if dist <= 10 else "10-25" if dist <= 25 else "25-45" if dist <= 45 else "45-65" if dist <= 65 else "65+"
            b = by_band.setdefault(band, [0, 0, 0, 0])
            if pred and got:
                tp += 1; b[0] += 1
            elif pred and not got:
                fp += 1; b[1] += 1
            elif got and not pred:
                fn += 1; b[2] += 1
            else:
                tn += 1; b[3] += 1
    total = tp + fp + fn + tn
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    acc = (tp + tn) / total if total else 0.0
    print(f"  pairs={total} TP={tp} FP={fp} FN={fn} TN={tn}")
    print(f"  precision={prec:.3f} recall={rec:.3f} accuracy={acc:.3f} "
          f"agree={(tp+tn)/total*100:.1f}%")
    print("  by distance band (band: TP/FP/FN/TN, recall, precision):")
    for band in ["0-10", "10-25", "25-45", "45-65", "65+"]:
        if band not in by_band:
            continue
        a, b_, c_, d_ = by_band[band]
        r = a / (a + c_) if a + c_ else 0.0
        p_ = a / (a + b_) if a + b_ else 0.0
        print(f"    {band:>6} m: {a:5d}/{b_:5d}/{c_:5d}/{d_:6d}  recall={r:.2f} precision={p_:.2f}")
    return dict(pairs=total, tp=tp, fp=fp, fn=fn, tn=tn, precision=prec, recall=rec, accuracy=acc)


if __name__ == "__main__":
    results = {}
    for mid, map_name, log in JOBS:
        if not (TOPD / f"{mid}.frames.jsonl.gz").exists():
            print("missing frames for", mid)
            continue
        results[mid[:8]] = calibrate(mid, map_name, log)
    (DATA / "calibration.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("\nwrote", DATA / "calibration.json")
