"""Full-match evaluation: round win rate + plant/defuse rates on fixed seeds.

Unlike the duel/site stages this runs complete 5v5 matches (terminate_on_death off),
so the numbers are comparable to "how the policy would actually play a map".

usage: python eval_matches.py bc2m.pt ppo_ft_v1.pt --episodes 4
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


def load(ckpt):
    sd = torch.load(ckpt, map_location="cpu", weights_only=True)
    if sd.get("value.weight") is not None and sd["value.weight"].shape[0] != 4:
        reps = 4 // max(1, sd["value.weight"].shape[0])
        sd["value.weight"] = sd["value.weight"].repeat(reps, 1)[:4]
        sd["value.bias"] = sd["value.bias"].repeat(reps)[:4]
    pol = PolicyNet(obs_dim=int(sd["trunk.0.weight"].shape[1]))
    pol.load_state_dict(sd)
    pol.eval()
    return pol


def run(ckpt, episodes=4, seed0=5000, npc_pool=("official-v2", "baseline", "cautious")):
    pol = load(ckpt) if ckpt else None
    env = Env(map_name="molo", seed=seed0, win_target=5, live_seconds=45,
              curriculum="full", terminate_on_death=False, npc_pool=npc_pool)
    tot = dict(rounds=0, won=0, lost=0, drawn=0, plants=0, defuses=0, damage=0.0,
               deaths=0, kills=0, vis=0, steps=0)
    for ep in range(episodes):
        obs, info = env.reset(seed=seed0 + ep)
        raw = info["raw"]
        while True:
            if raw.get("visible"):
                tot["vis"] += 1
            if pol is not None:
                a, _, _, _ = act_one(pol, obs, deterministic=True)
            else:
                me = raw["me"]
                vis = raw.get("visible") or []
                a = {"weapon_slot": 0 if (me.get("weapons") or [None])[0] else 1, "move_forward": 0.7}
                if vis:
                    e = min(vis, key=lambda v: (v["x"] - me["x"]) ** 2 + (v["y"] - me["y"]) ** 2)
                    dx, dy = e["x"] - me["x"], e["y"] - me["y"]
                    yaw = (math.atan2(-dy, dx) - me["yaw"] + math.pi) % (2 * math.pi) - math.pi
                    a["yaw_rate"] = max(-1, min(1, yaw / 0.15))
                    a["fire"] = abs(yaw) < 0.06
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
        if w.winner is None and w.finished:
            tot["drawn"] += 1
        for e in w.events:
            if e.get("type") == "plant_complete":
                tot["plants"] += 1
            elif e.get("type") == "defuse_complete":
                tot["defuses"] += 1
        p = w.players[env.learner_seat]
        tot["kills"] += p["kills"]; tot["deaths"] += p["deaths"]; tot["damage"] += p["damage"]
    env.close()
    r = max(1, tot["rounds"])
    wr = 100.0 * tot["won"] / r
    print(f"  {Path(ckpt).name if ckpt else 'scripted':16s} ep={episodes} rounds={tot['rounds']:3d} "
          f"| round wins {tot['won']:2d}-{tot['lost']:2d} ({wr:5.1f}%) "
          f"| plants={tot['plants']:3d} defuses={tot['defuses']:2d} "
          f"| kills={tot['kills']:3d} deaths={tot['deaths']:3d} dmg={tot['damage']:7.1f} "
          f"| vis%={100*tot['vis']/max(1,tot['steps']):4.1f}")
    return tot


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    eps = 4
    for i, a in enumerate(sys.argv):
        if a == "--episodes":
            eps = int(sys.argv[i + 1])
    print(f"=== full 5v5, {eps} episodes, fixed seeds ===")
    run(None, eps)
    for c in args:
        run(c, eps)
