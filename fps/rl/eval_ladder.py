"""Ladder evaluation with non-saturated metrics.

Reports, for a given staged distance / curriculum:
  - clear rate: fraction of episodes where ALL staged enemies died
  - visible-step share (anti-hide check)
  - plants / defuses completed
  - kills, deaths, K/D, damage

usage: python eval_ladder.py [--gap 6|15|25] [--mode duel|2v2|full|plant]
"""
import argparse
import math
import sys
from pathlib import Path

import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fps_env import Env
from hiero import HieroPolicy, load
from policy_net import act_one


def run(label, ckpt, mode, gap, episodes, seed0, hiero_nav=None):
    pol = None
    hiero = None
    if hiero_nav:
        hiero = HieroPolicy(hiero_nav, ckpt)
    elif ckpt:
        pol = load(ckpt)
    env = Env(map_name="molo", seed=seed0, win_target=5, live_seconds=45,
              curriculum=mode, duel_gap=gap, terminate_on_death=False,
              force_carrier=True, npc_pool=("official-v2",))
    clear = 0
    vis = steps = 0
    plants = defuses = 0
    k = d = 0
    dmg = 0.0
    for ep in range(episodes):
        obs, info = env.reset(seed=seed0 + ep)
        raw = info["raw"]
        while True:
            if raw.get("visible"):
                vis += 1
            if hiero is not None:
                a, _ = hiero.act(obs, raw)
            elif pol is not None:
                a, _, _, _ = act_one(pol, obs, deterministic=True)
            else:
                a = {"weapon_slot": 0, "move_forward": 0.5}
            obs, r, done, info = env.step(a)
            raw = info["raw"]
            steps += 1
            if done:
                break
        w = env.world
        staged = list(env.staged_theirs) if env.staged_theirs else []
        if staged and all(not w.players[s]["alive"] for s in staged):
            clear += 1
        for e in w.events:
            if e.get("type") == "plant_complete_detail":
                plants += 1
            elif e.get("type") == "defuse_complete_detail":
                defuses += 1
        k += info["kills"]; d += info["deaths"]; dmg += info["damage"]
    env.close()
    print(f"  {label:26s} {mode:5s} gap={gap:>4} n={episodes:2d} | clear={100*clear/episodes:5.1f}% "
          f"| vis%={100*vis/max(1,steps):5.1f} | plants={plants:3d} defuses={defuses:2d} "
          f"| kills={k:3d} deaths={d:3d} K/D={k/max(1,d):5.2f} dmg={dmg:7.1f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--gap", type=float, default=6.0)
    ap.add_argument("--episodes", type=int, default=10)
    args = ap.parse_args()
    g = args.gap
    n = args.episodes
    print(f"=== ladder eval, gap={g} m, {n} episodes ===")
    run("scripted", None, "duel", g, n, 9400)
    run("duel-PPO", "ppo_duel_v2.pt", "duel", g, n, 9400)
    run("stable best", "ppo_2v2_stable_best.pt", "duel", g, n, 9400)
    print(f"=== 2v2, gap={g} m ===")
    run("duel-PPO", "ppo_duel_v2.pt", "2v2", g, n, 9500)
    run("stable best", "ppo_2v2_stable_best.pt", "2v2", g, n, 9500)
    print("=== full 5v5 (learner forced carrier) ===")
    run("hiero (BC nav + duel PPO)", "ppo_duel_v2.pt", "full", g, 4, 9600, hiero_nav="bc2m.pt")
