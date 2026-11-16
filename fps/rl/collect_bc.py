"""Collect behaviour-cloning data from the FPS Lab by recording teacher-policy matches.

The lab writes training-seat<N>.jsonl.gz for all ten seats when record=True; we keep the
five seats of team 0 (the teacher) and encode (observation -> applied_action) pairs.

usage:
  python collect_bc.py --maps molo,mirage --seeds 11,12 --teacher baseline \
      --opponent cautious --out bc_data.npz
"""
import argparse
import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fps_features as F  # noqa: E402

LAB = HERE.parent / "pr25new" / "tools" / "fpslab"
sys.path.insert(0, str(LAB))
from fpslab.runner import run_match  # noqa: E402

MATCH_ROOT = LAB / "data" / "matches"


def match_cfg(game_map, seed, win_target, live_seconds):
    return dict(map=game_map, seed=seed, preset="quick", win_target=win_target,
                buy_seconds=2.0, live_seconds=live_seconds, post_seconds=1.0,
                plant_seconds=2.0, fuse_seconds=20.0, kit_seconds=3.0, no_kit_seconds=6.0)


def harvest(match_id, team=0):
    rows = []
    for seat in range(team * 5, team * 5 + 5):
        path = MATCH_ROOT / match_id / f"training-seat{seat}.jsonl.gz"
        if not path.exists():
            print(f"  ! missing {path.name}")
            continue
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            for line in fh:
                row = json.loads(line)
                if "observation" not in row:
                    continue
                action = row.get("applied_action") or row.get("action") or {}
                rows.append((row["observation"], action))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--maps", default="molo")
    ap.add_argument("--seeds", default="11,12")
    ap.add_argument("--teacher", default="baseline")
    ap.add_argument("--opponent", default="cautious")
    ap.add_argument("--win-target", type=int, default=5)
    ap.add_argument("--live-seconds", type=float, default=60.0)
    ap.add_argument("--out", default="bc_data.npz")
    a = ap.parse_args()

    maps = [m for m in a.maps.split(",") if m]
    seeds = [int(s) for s in a.seeds.split(",") if s]
    X, YC, YF, YU, YS = [], [], [], [], []
    t0 = time.perf_counter()
    for game_map in maps:
        for seed in seeds:
            before = set(p.name for p in MATCH_ROOT.iterdir()) if MATCH_ROOT.exists() else set()
            cfg = match_cfg(game_map, seed, a.win_target, a.live_seconds)
            res = run_match(cfg, [a.teacher, a.opponent], record=True)
            mid = res["id"]
            rows = harvest(mid, team=0)
            for obs, action in rows:
                X.append(F.encode(obs))
                c, fl, u, s = F.label(action)
                YC.append(c); YF.append(fl); YU.append(u); YS.append(s)
            # tidy the recorded match dir: keep source-snapshot+manifest, drop per-decision logs
            d = MATCH_ROOT / mid
            for f in d.glob("training-seat*.jsonl.gz"):
                f.unlink()
            print(f"  {game_map} seed={seed} match={mid[:8]} rows={len(rows)} "
                  f"rounds={res.get('round_wins')} total={len(X)} "
                  f"elapsed={time.perf_counter()-t0:.1f}s", flush=True)
    X = np.asarray(X, dtype=np.float32)
    np.savez_compressed(
        a.out,
        X=X,
        y_cont=np.asarray(YC, dtype=np.float32),
        y_flags=np.asarray(YF, dtype=np.float32),
        y_use=np.asarray(YU, dtype=np.int64),
        y_slot=np.asarray(YS, dtype=np.int64),
        meta=np.array([a.teacher, a.opponent, ",".join(maps), ",".join(map(str, seeds)),
                       str(a.win_target), str(a.live_seconds)], dtype=object),
    )
    print(f"\nwrote {a.out}: X={X.shape} cont={len(YC)} flags={len(YF)} use={len(YU)} slot={len(YS)}")
    print(f"wall {time.perf_counter()-t0:.1f}s")


if __name__ == "__main__":
    main()
