"""Diagnose a trained checkpoint: does it see enemies? does it fire? does it move?"""
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fps_env import Env
from policy_net import PolicyNet, act_one


def run(ckpt=None, episodes=3, deterministic=True, seed0=500):
    pol = None
    if ckpt:
        pol = PolicyNet()
        pol.load_state_dict(torch.load(ckpt, map_location="cpu", weights_only=True))
        pol.eval()
    env = Env(map_name="molo", seed=seed0, win_target=3, live_seconds=45,
              npc_pool=("official-v2", "baseline", "cautious"))
    agg = dict(steps=0, visible_steps=0, fire_steps=0, alive_steps=0, damage=0.0,
               dist=0.0, kills=0, deaths=0, ret=0.0)
    for ep in range(episodes):
        obs, info = env.reset(seed=seed0 + ep)
        prev = None
        ep_ret = 0.0
        while True:
            raw = info["raw"]
            vis = raw.get("visible") or []
            if pol is not None:
                a, _, _, _ = act_one(pol, obs, deterministic=deterministic)
            else:
                me = raw["me"]
                import math
                a = {"weapon_slot": 0 if (me.get("weapons") or [None])[0] else 1, "move_forward": 0.7}
                if vis:
                    e = min(vis, key=lambda v: (v["x"] - me["x"]) ** 2 + (v["y"] - me["y"]) ** 2)
                    dx, dy = e["x"] - me["x"], e["y"] - me["y"]
                    yaw = (math.atan2(-dy, dx) - me["yaw"] + math.pi) % (2 * math.pi) - math.pi
                    a["yaw_rate"] = max(-1, min(1, yaw / 0.15))
                    a["fire"] = abs(yaw) < 0.08
            pos = (raw["me"]["x"], raw["me"]["y"])
            nobs, r, done, info = env.step(a)
            agg["steps"] += 1
            agg["visible_steps"] += 1 if vis else 0
            agg["fire_steps"] += 1 if a.get("fire") else 0
            agg["alive_steps"] += 1 if info["alive"] else 0
            if prev is not None:
                import math as _m
                agg["dist"] += _m.hypot(pos[0] - prev[0], pos[1] - prev[1])
            prev = pos
            ep_ret += r
            obs = nobs
            if done:
                break
        agg["damage"] += info["damage"]; agg["kills"] += info["kills"]; agg["deaths"] += info["deaths"]
        agg["ret"] += ep_ret
    env.close()
    n = agg["steps"]
    print(f"ckpt={ckpt or 'scripted'} episodes={episodes}")
    print(f"  steps={n} | visible-step%={100*agg['visible_steps']/n:.2f} | fire-step%={100*agg['fire_steps']/n:.2f} "
          f"| alive-step%={100*agg['alive_steps']/n:.1f}")
    print(f"  damage={agg['damage']:.0f} kills={agg['kills']} deaths={agg['deaths']} "
          f"| path length={agg['dist']:.0f} m | mean return={agg['ret']/episodes:+.2f}")


if __name__ == "__main__":
    run(None, episodes=2)
    print()
    run(HERE / "ppo_molo_v1.pt", episodes=3)
