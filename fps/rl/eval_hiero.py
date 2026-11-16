"""Compare policy variants over full 5v5 matches on fixed seeds.

Variants: scripted forward, BC-only, duel-PPO-only, hierarchical (BC nav + duel PPO combat).
Metrics: round win rate, plants, defuses, kills/deaths/damage, visible-step share, branch split.
"""
import math
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fps_env import Env
from policy_net import PolicyNet, act_one

EPISODES = 4
SEED0 = 7000


from hiero import HieroPolicy, load


def scripted(raw):
    me = raw["me"]
    vis = raw.get("visible") or []
    a = {"weapon_slot": 0 if (me.get("weapons") or [None])[0] else 1, "move_forward": 0.7}
    if vis:
        e = min(vis, key=lambda v: (v["x"] - me["x"]) ** 2 + (v["y"] - me["y"]) ** 2)
        dx, dy = e["x"] - me["x"], e["y"] - me["y"]
        yaw = (math.atan2(-dy, dx) - me["yaw"] + math.pi) % (2 * math.pi) - math.pi
        a["yaw_rate"] = max(-1, min(1, yaw / 0.15))
        a["fire"] = abs(yaw) < 0.06
    return a


def run(label, kind, nav=None, combat=None, episodes=EPISODES):
    env = Env(map_name="molo", seed=SEED0, win_target=5, live_seconds=45,
              curriculum="full", terminate_on_death=False,
              npc_pool=("official-v2", "baseline", "cautious"))
    hiero = None
    pol = None
    if kind == "hiero":
        hiero = HieroPolicy(nav, combat)
    elif kind == "single":
        pol = load(combat)
    tot = dict(rounds=0, won=0, lost=0, plants=0, defuses=0, kills=0, deaths=0,
               damage=0.0, vis=0, steps=0)
    for ep in range(episodes):
        obs, info = env.reset(seed=SEED0 + ep)
        raw = info["raw"]
        while True:
            if raw.get("visible"):
                tot["vis"] += 1
            if hiero is not None:
                a, _ = hiero.act(obs, raw)
            elif pol is not None:
                a, _, _, _ = act_one(pol, obs, deterministic=True)
            else:
                a = scripted(raw)
            obs, r, done, info = env.step(a)
            raw = info["raw"]
            tot["steps"] += 1
            if done:
                break
        w = env.world
        team = env.learner_team
        tot["rounds"] += len(w.round_history)
        tot["won"] += w.wins[team]
        tot["lost"] += w.wins[1 - team]
        for e in w.events:
            if e.get("type") == "plant_complete":
                tot["plants"] += 1
            elif e.get("type") == "defuse_complete":
                tot["defuses"] += 1
        p = w.players[env.learner_seat]
        tot["kills"] += p["kills"]; tot["deaths"] += p["deaths"]; tot["damage"] += p["damage"]
    env.close()
    r = max(1, tot["rounds"])
    extra = ""
    if hiero is not None:
        s = hiero.stats
        extra = f" | branch nav/combat={s['nav']}/{s['combat']}"
    print(f"  {label:22s} rounds={tot['rounds']:3d} wins {tot['won']:2d}-{tot['lost']:2d} "
          f"({100*tot['won']/r:5.1f}%) | plants={tot['plants']:3d} defuses={tot['defuses']:2d} "
          f"| kills={tot['kills']:3d} deaths={tot['deaths']:3d} dmg={tot['damage']:7.1f} "
          f"| vis%={100*tot['vis']/max(1,tot['steps']):4.1f}{extra}")
    return tot


if __name__ == "__main__":
    print(f"=== full 5v5, {EPISODES} episodes, seeds {SEED0}.. ===")
    run("scripted-forward", "scripted")
    run("BC-only (nav)", "single", combat="bc2m.pt")
    run("duel-PPO-only", "single", combat="ppo_duel_v2.pt")
    run("hierarchical", "hiero", nav="bc2m.pt", combat="ppo_duel_v2.pt")
