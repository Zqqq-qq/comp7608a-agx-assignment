"""Collect behaviour-cloning data from the lab with the CURRENT 65-dim encoding.

Teachers are the scripted policies (baseline / cautious) and the official v2 example.
Both teams are recorded, so the data covers attack and defend seats.

usage: python bc_collect.py --target 500000 --workers 12 --out bc65.npz
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
AST_ARR = None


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
    from fps_env import Env          # sets sys.path for fpslab
    from fpslab.engine import Config, World
    from fpslab.maps import Map

    teachers, quota, seed = args
    game_map = Map("molo")
    env = Env(map_name="molo", seed=seed, npc_pool=teachers)   # used for encoding helpers only
    X, A = [], []
    rng = _np.random.default_rng(seed)
    rounds_done = 0
    while len(X) < quota:
        cfg = Config.from_dict(dict(map="molo", seed=int(rng.integers(0, 2**31)), preset="quick",
                                    win_target=4, buy_seconds=2.0, live_seconds=45.0,
                                    post_seconds=1.0, plant_seconds=2.0, fuse_seconds=20.0,
                                    kit_seconds=3.0, no_kit_seconds=6.0))
        world = World(cfg, game_map)
        env.world = world
        env.npc_mem = {s: _np.zeros(5, dtype=_np.float32) for s in range(10)}
        env.npc_age = {s: 5.0 for s in range(10)}
        pol = [_mk_teacher(teachers[s % len(teachers)], s, game_map, cfg.seed) for s in range(10)]
        steps = 0
        while not world.finished and steps < 4000 and len(X) < quota:
            obs_all = [world.observe(i, first=steps == 0) for i in range(10)]
            actions = []
            for s in range(10):
                try:
                    actions.append(pol[s].act(obs_all[s]))
                except Exception:
                    actions.append({})
            world.step(actions)
            steps += 1
            for s in range(10):
                X.append(env._encode_for(s, obs_all[s]))
                A.append(act_vector(world.last_actions[s]))
        rounds_done += len(world.round_history)
    env.close()
    return _np.asarray(X[:quota], dtype=_np.float32), _np.asarray(A[:quota], dtype=_np.float32), rounds_done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=500000)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--teachers", default="official-v2,baseline")
    ap.add_argument("--out", default="bc65.npz")
    a = ap.parse_args()
    per = a.target // a.workers
    jobs = [(tuple(a.teachers.split(",")), per, 3000 + i * 97) for i in range(a.workers)]
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        results = list(pool.map(worker, jobs))
    X = np.concatenate([r[0] for r in results])
    A = np.concatenate([r[1] for r in results])
    rounds = sum(r[2] for r in results)
    if a.target >= 1_000_000:
        np.savez(a.out, X=X, A=A)          # uncompressed: large targets compress too slowly
    else:
        np.savez_compressed(a.out, X=X, A=A)
    print(f"wrote {a.out}: X={X.shape} A={A.shape} rounds={rounds}")
    print(f"  fire rate={A[:,4].mean():.4f} crouch={A[:,5].mean():.4f} reload={A[:,6].mean():.4f}")
    print(f"  use dist={np.bincount(A[:,7].astype(int), minlength=4)} slot dist={np.bincount(A[:,8].astype(int), minlength=3)}")
    print(f"  cont mean={X[:,:4].mean(axis=0).round(3)} label cont mean={A[:,:4].mean(axis=0).round(3)}")


if __name__ == "__main__":
    main()
