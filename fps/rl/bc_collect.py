"""Collect behaviour-cloning data from the lab with the 65-dim encoding.

Teachers can be scripted (`baseline`/`cautious`), the official example (`official-v2`),
or a *mixed* teacher that walks with `official-v2` and fights with a learned checkpoint
(`--combat-ckpt`). All ten seats are recorded, so attack and defend are both covered.

usage:
  python bc_collect.py --target 1200000 --workers 8 --maps molo,borgo,mirage,dust2,nevaio \
      --teachers official-v2 --out bc_v2.npz --meta-out bc_v2.meta.json

  python bc_collect.py --target 1200000 --workers 8 --maps molo \
      --teachers official-v2 --combat-ckpt ppo_duel_v2.pt --combat-range 10 \
      --out bc_mixed.npz --meta-out bc_mixed.meta.json
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def _mk_teacher(name, seat, game_map, seed):
    from fps_env import AGENT_FILES, FileAgent, HidingBot, EvasiveBot
    from fpslab.policies import BUILTINS, Policy as ScriptPolicy
    if name in AGENT_FILES:
        return FileAgent(AGENT_FILES[name], seat, seed)
    if name in BUILTINS:
        return ScriptPolicy(game_map, name)
    if name == "hiding":
        return HidingBot(seat, seed)
    if name == "evasive":
        return EvasiveBot(seat, seed)
    raise ValueError("unknown teacher: " + name)


def act_vector(act):
    """(applied action dict) -> 9-vector used by the policy net."""
    import fps_features as F
    c, fl, use, slot = F.label(act)
    return list(c) + list(fl) + [float(use), float(slot)]


def worker(args):
    import sys as _sys
    _sys.path.insert(0, str(Path(__file__).resolve().parent))
    import numpy as _np
    from fps_env import Env
    from fpslab.engine import Config, World
    from fpslab.maps import Map
    from mixed_teacher import MixedTeacher

    teachers, quota, seed, map_name, combat_ckpt, combat_range = args
    game_map = Map(map_name)
    env = Env(map_name=map_name, seed=seed, npc_pool=teachers)   # encoding helpers only

    combat_fn = None
    if combat_ckpt:
        from hiero import load as _load_policy
        from policy_net import act_one as _act_one
        combat_pol = _load_policy(combat_ckpt)

        def combat_fn(feat):
            a, _, _, _ = _act_one(combat_pol, feat, deterministic=True)
            return a

    X, A = [], []
    fights = 0
    navs = 0
    rng = _np.random.default_rng(seed)
    while len(X) < quota:
        cfg = Config.from_dict(dict(map=map_name, seed=int(rng.integers(0, 2**31)), preset="quick",
                                    win_target=4, buy_seconds=2.0, live_seconds=45.0,
                                    post_seconds=1.0, plant_seconds=2.0, fuse_seconds=20.0,
                                    kit_seconds=3.0, no_kit_seconds=6.0))
        world = World(cfg, game_map)
        env.world = world
        env.npc_mem = {s: _np.zeros(5, dtype=_np.float32) for s in range(10)}
        env.npc_age = {s: 5.0 for s in range(10)}

        pol = []
        for s in range(10):
            nav = _mk_teacher(teachers[s % len(teachers)], s, game_map, cfg.seed)
            if combat_fn is not None:
                nav = MixedTeacher(nav, combat_fn, enter_range=combat_range,
                                   exit_range=combat_range + 4.0)
            pol.append(nav)

        steps = 0
        while not world.finished and steps < 4000 and len(X) < quota:
            obs_all = [world.observe(i, first=steps == 0) for i in range(10)]
            feats = [env._encode_for(s, obs_all[s]) for s in range(10)]
            actions = []
            for s in range(10):
                try:
                    t = pol[s]
                    if isinstance(t, MixedTeacher):
                        actions.append(t.act_with_feat(obs_all[s], feats[s]))
                        fights, navs = t.stats["combat"], t.stats["nav"]
                    else:
                        actions.append(t.act(obs_all[s]))
                except Exception:
                    actions.append({})
            world.step(actions)
            steps += 1
            for s in range(10):
                X.append(feats[s])
                A.append(act_vector(world.last_actions[s]))
    env.close()
    return (_np.asarray(X[:quota], dtype=_np.float32),
            _np.asarray(A[:quota], dtype=_np.float32),
            len(world.round_history), fights, navs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=500000)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--maps", default="molo", help="comma list of map names")
    ap.add_argument("--teachers", default="official-v2,baseline")
    ap.add_argument("--combat-ckpt", default="", help="optional learned combat policy")
    ap.add_argument("--combat-range", type=float, default=10.0)
    ap.add_argument("--out", default="bc65.npz")
    ap.add_argument("--meta-out", default="")
    a = ap.parse_args()

    maps = [m.strip() for m in a.maps.split(",") if m.strip()]
    per = max(1, a.target // (a.workers * len(maps)))
    jobs = []
    for mi, m in enumerate(maps):
        for i in range(a.workers):
            jobs.append((tuple(a.teachers.split(",")), per,
                         3000 + mi * 1000 + i * 97, m, a.combat_ckpt, a.combat_range))

    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        results = list(pool.map(worker, jobs))

    X = np.concatenate([r[0] for r in results])
    A = np.concatenate([r[1] for r in results])
    rounds = sum(r[2] for r in results)
    fights = sum(r[3] for r in results)
    navs = sum(r[4] for r in results)

    if X.shape[0] > 1_000_000:
        np.savez(a.out, X=X, A=A)
    else:
        np.savez_compressed(a.out, X=X, A=A)

    use_dist = np.bincount(A[:, 7].astype(int), minlength=4).tolist()
    slot_dist = np.bincount(A[:, 8].astype(int), minlength=3).tolist()
    stats = dict(
        samples=int(X.shape[0]), obs_dim=int(X.shape[1]), act_dim=int(A.shape[1]),
        maps=maps, teachers=a.teachers, combat_ckpt=a.combat_ckpt or None,
        combat_range=a.combat_range, rounds=rounds,
        fire_rate=float(A[:, 4].mean()), crouch_rate=float(A[:, 5].mean()),
        reload_rate=float(A[:, 6].mean()), use_dist=use_dist, slot_dist=slot_dist,
        mean_abs_forward=float(np.abs(A[:, 0]).mean()),
        mean_abs_right=float(np.abs(A[:, 1]).mean()),
        combat_steps=fights, nav_steps=navs,
        label_cont_mean=[round(float(v), 4) for v in A[:, :4].mean(axis=0)],
    )
    print(json.dumps(stats, ensure_ascii=False, indent=1))
    if a.meta_out:
        Path(a.meta_out).write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
        print("meta ->", a.meta_out)


if __name__ == "__main__":
    main()
