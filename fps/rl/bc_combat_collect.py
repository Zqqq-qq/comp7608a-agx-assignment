"""Collect combat samples: the learner seat is our duel net, staged so contact exists.

Why a separate collector: in full matches the learner sees an enemy in ~0.2% of steps,
so a mixed teacher produces almost no combat samples. Here the duel curriculum places the
learner 6-15 m from an enemy with guaranteed line of sight, which is exactly the regime
where the duel checkpoint wins. The two datasets are then merged for one student.

usage:
  python bc_combat_collect.py --target 250000 --episodes 400 --gaps 6-15 --out bc_combat.npz
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=250000)
    ap.add_argument("--episodes", type=int, default=400)
    ap.add_argument("--ckpt", default="ppo_duel_v2.pt")
    ap.add_argument("--curriculum", default="duel")
    ap.add_argument("--gaps", default="6-15")
    ap.add_argument("--map", default="molo")
    ap.add_argument("--seed", type=int, default=7777)
    ap.add_argument("--out", default="bc_combat.npz")
    a = ap.parse_args()

    from fps_env import Env
    from hiero import load
    from policy_net import act_one
    import fps_features as F

    lo, hi = [float(x) for x in a.gaps.split("-")]
    pol = load(a.ckpt)
    rng = np.random.default_rng(a.seed)

    env = Env(map_name=a.map, seed=a.seed, win_target=3, live_seconds=45.0,
              curriculum=a.curriculum, terminate_on_death=True,
              npc_pool=("official-v2",))
    X, A = [], []
    ep = 0
    while len(X) < a.target and ep < a.episodes:
        gap = float(rng.uniform(lo, hi))
        env.duel_gap = gap
        obs, info = env.reset(seed=int(a.seed + ep))
        raw = info["raw"]
        steps = 0
        while len(X) < a.target and steps < 600:
            if raw.get("phase") == "live":
                v = act_one(pol, obs, deterministic=True)[0]
                c, fl, use, slot = F.label(v)
                X.append(obs)
                A.append(list(c) + list(fl) + [float(use), float(slot)])
                obs, r, done, info = env.step(v)
            else:
                obs, r, done, info = env.step({"weapon_slot": 1})
            raw = info["raw"]
            steps += 1
            if done:
                break
        ep += 1
    env.close()

    X = np.asarray(X, dtype=np.float32)
    A = np.asarray(A, dtype=np.float32)
    np.savez_compressed(a.out, X=X, A=A)
    stats = dict(samples=int(X.shape[0]), episodes=ep, curriculum=a.curriculum,
                 gaps=a.gaps, fire_rate=float(A[:, 4].mean()),
                 mean_abs_forward=float(np.abs(A[:, 0]).mean()),
                 use_dist=np.bincount(A[:, 7].astype(int), minlength=4).tolist(),
                 slot_dist=np.bincount(A[:, 8].astype(int), minlength=3).tolist())
    print(json.dumps(stats, ensure_ascii=False, indent=1))
    Path(a.out.replace(".npz", ".meta.json")).write_text(json.dumps(stats, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
