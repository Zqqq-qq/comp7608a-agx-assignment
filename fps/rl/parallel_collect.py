"""Parallel episode collection: N worker processes, each running its own Env.

Windows-safe: workers are module-level functions and everything they need is
importable from this module (spawn start method).

usage: python parallel_collect.py --workers 12 --seconds 30 --win-target 3 --live 45
"""
import argparse
import math
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent


def worker(args):
    import sys as _sys
    _sys.path.insert(0, str(HERE))
    from fps_env import Env

    map_name, win_target, live, sound_model, seconds, seed = args
    env = Env(map_name=map_name, seed=seed, win_target=win_target, live_seconds=live,
              sound_model=sound_model, npc_pool=("official-v2", "baseline", "cautious"))
    t0 = time.perf_counter()
    episodes = steps = 0
    rets, kills, deaths, damage = [], 0, 0, 0.0
    while time.perf_counter() - t0 < seconds:
        obs, info = env.reset(seed=seed + episodes * 17)
        ep_r = 0.0
        while True:
            raw = info["raw"]
            me = raw["me"]
            vis = raw.get("visible") or []
            a = {"weapon_slot": 0 if (me.get("weapons") or [None])[0] else 1, "move_forward": 0.7}
            if vis:
                e = min(vis, key=lambda v: (v["x"] - me["x"]) ** 2 + (v["y"] - me["y"]) ** 2)
                dx, dy = e["x"] - me["x"], e["y"] - me["y"]
                yaw = (math.atan2(-dy, dx) - me["yaw"] + math.pi) % (2 * math.pi) - math.pi
                a["yaw_rate"] = max(-1, min(1, yaw / 0.15))
                a["fire"] = abs(yaw) < 0.08
            obs, r, done, info = env.step(a)
            ep_r += r
            steps += 1
            if done:
                break
        rets.append(ep_r)
        kills += info["kills"]
        deaths += info["deaths"]
        damage += info["damage"]
        episodes += 1
    env.close()
    return dict(episodes=episodes, steps=steps, rets=rets, kills=kills, deaths=deaths,
                damage=damage, seconds=time.perf_counter() - t0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--seconds", type=float, default=30.0)
    ap.add_argument("--win-target", type=int, default=3)
    ap.add_argument("--live", type=float, default=45.0)
    ap.add_argument("--sound", default="spatial")
    ap.add_argument("--map", default="molo")
    a = ap.parse_args()

    jobs = [(a.map, a.win_target, a.live, a.sound, a.seconds, 1000 + i * 101) for i in range(a.workers)]
    t0 = time.perf_counter()
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        results = list(pool.map(worker, jobs))
    wall = time.perf_counter() - t0
    eps = sum(r["episodes"] for r in results)
    steps = sum(r["steps"] for r in results)
    rets = [x for r in results for x in r["rets"]]
    kills = sum(r["kills"] for r in results)
    deaths = sum(r["deaths"] for r in results)
    dmg = sum(r["damage"] for r in results)
    print(f"workers={a.workers} map={a.map} win_target={a.win_target} live={a.live} sound={a.sound} wall={wall:.1f}s")
    print(f"  episodes={eps} steps={steps} decisions/episode={steps/max(1,eps):.0f}")
    print(f"  throughput: {eps/wall*3600:,.0f} episodes/hour | {steps/wall:,.0f} steps/s")
    print(f"  mean return={sum(rets)/max(1,len(rets)):+.3f}")
    print(f"  learner kills={kills} deaths={deaths} damage={dmg:.0f} over {eps} episodes")


if __name__ == "__main__":
    main()
