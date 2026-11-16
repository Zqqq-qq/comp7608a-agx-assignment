"""Evaluate a checkpoint on a curriculum stage vs the scripted baseline."""
import math
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fps_env import Env
from policy_net import PolicyNet, act_one


def scripted(raw):
    me = raw["me"]
    vis = raw.get("visible") or []
    a = {"weapon_slot": 0 if (me.get("weapons") or [None])[0] else 1}
    if vis:
        e = min(vis, key=lambda v: (v["x"] - me["x"]) ** 2 + (v["y"] - me["y"]) ** 2)
        dx, dy = e["x"] - me["x"], e["y"] - me["y"]
        yaw = (math.atan2(-dy, dx) - me["yaw"] + math.pi) % (2 * math.pi) - math.pi
        a["yaw_rate"] = max(-1, min(1, yaw / 0.15))
        dz = e["z"] + 1.18 - me["z"] - 1.62
        pitch = math.atan2(dz, max(0.1, math.hypot(dx, dy))) - me["pitch"]
        a["pitch_rate"] = max(-1, min(1, pitch / 0.1))
        a["crouch"] = True
        a["fire"] = abs(yaw) < 0.05 and abs(pitch) < 0.05
    else:
        a["move_forward"] = 0.7
    return a


def run(mode, episodes, ckpt=None, npc_pool=None, seed0=1200):
    pol = None
    if ckpt:
        sd = torch.load(ckpt, map_location="cpu", weights_only=True)
        pol = PolicyNet(obs_dim=int(sd["trunk.0.weight"].shape[1]))
        pol.load_state_dict(sd)
        pol.eval()
    env = Env(map_name="molo", seed=seed0, win_target=5, live_seconds=45,
              curriculum=mode, npc_pool=npc_pool or ("official-v2", "baseline", "cautious"))
    rows = []
    for ep in range(episodes):
        obs, info = env.reset(seed=seed0 + ep)
        steps = vis = fire = 0
        while True:
            raw = info["raw"]
            if raw.get("visible"):
                vis += 1
            if pol is not None:
                a, _, _, _ = act_one(pol, obs, deterministic=True)
            else:
                a = scripted(raw)
            if a.get("fire"):
                fire += 1
            obs, r, done, info = env.step(a)
            steps += 1
            if done:
                break
        rows.append(dict(steps=steps, vis=vis, fire=fire, kills=info["kills"],
                         deaths=info["deaths"], damage=info["damage"]))
    env.close()
    s = {k: sum(r[k] for r in rows) for k in rows[0]}
    n = len(rows)
    k, d = s["kills"], s["deaths"]
    tag = "learned" if ckpt else "scripted"
    print(f"  {mode:8s} {tag:9s} n={n:3d} | kills/ep={k/n:.2f} deaths/ep={d/n:.2f} "
          f"dmg/ep={s['damage']/n:7.1f} | K/D={k/max(1,d):5.2f} "
          f"| vis%={100*s['vis']/max(1,s['steps']):5.1f} fire%={100*s['fire']/max(1,s['steps']):5.1f} "
          f"steps/ep={s['steps']/n:5.0f}")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "2v2"
    ckpt = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    pool = tuple(sys.argv[3].split(",")) if len(sys.argv) > 3 else None
    print(f"=== {mode} ===")
    run(mode, 20, None, pool)
    if ckpt:
        run(mode, 20, ckpt, pool)
