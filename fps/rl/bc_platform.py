"""B: behavioural cloning on our own platform logs (71k real decisions).

Labels come from `applied_action` (the action the engine actually applied), features
from the same 65-dim encoder the policy uses at deployment:
    fps_features.encode(obs)  (56) + objective/readiness (4) + memory (5)

This is the only imitation data whose *observations* are platform-true, so it avoids
the observation-reconstruction blocker (F006 8.1).

usage: python bc_platform.py [--epochs 6]
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

HERE = Path(__file__).resolve().parent
LAB = HERE.parent / "pr25new" / "tools" / "fpslab"
sys.path.insert(0, str(LAB))
sys.path.insert(0, str(HERE))
from fpslab.maps import Map              # noqa: E402
import fps_features                       # noqa: E402
from policy_net import PolicyNet          # noqa: E402

DATA = HERE.parent / "data"
LOGS = [
    ("training-eef12662.jsonl", "mirage"),
    ("training-2d236000.jsonl", "borgo"),
]
USE_MAP = {"none": 0, "plant": 1, "defuse": 2, "pickup": 3}


def goal_for(obs, sites, me):
    bomb = obs.get("bomb") or {}
    if bomb.get("state") == "planted" and bomb.get("position"):
        return bomb["position"][0], bomb["position"][1]
    if me.get("carrying_bomb"):
        best = min(sites, key=lambda s: (s["center"][0] - me["x"]) ** 2 + (s["center"][1] - me["y"]) ** 2)
        return best["center"][0], best["center"][1]
    best = min(sites, key=lambda s: (s["center"][0] - me["x"]) ** 2 + (s["center"][1] - me["y"]) ** 2)
    return best["center"][0], best["center"][1]


def build():
    X, Y = [], []
    stats = dict(rows=0, kept=0, fires=0, plants=0, defuses=0)
    for fname, map_name in LOGS:
        path = DATA / fname
        if not path.exists():
            print("missing", fname)
            continue
        sites = Map(map_name).sites
        mem = {s: np.zeros(5, dtype=np.float32) for s in range(10)}
        age = {s: 5.0 for s in range(10)}
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line)
                obs = r.get("observation")
                aa = r.get("applied_action")
                if not obs or not aa:
                    continue
                stats["rows"] += 1
                me = obs.get("me") or {}
                seat = int(obs.get("seat", r.get("seat", 0)))
                if not me.get("alive") or obs.get("phase") != "live":
                    continue
                base = np.asarray(fps_features.encode(obs), dtype=np.float32)
                gx, gy = goal_for(obs, sites, me)
                dx, dy = gx - me["x"], gy - me["y"]
                dist = math.hypot(dx, dy)
                rel = (math.atan2(-dy, dx) - (me.get("yaw") or 0.0) + math.pi) % (2 * math.pi) - math.pi
                gun = None
                slot_now = int(me.get("active_slot", 1) or 0)
                ws = me.get("weapons") or []
                if 0 <= slot_now < len(ws):
                    gun = ws[slot_now]
                ready = 1.0 if (gun and (gun.get("shot_ready") or 0) <= obs.get("match_tick", 0)
                                and gun.get("ammo") and not gun.get("reload_until")) else 0.0
                obj = np.asarray([math.sin(rel), math.cos(rel), min(1.0, dist / 65.0), ready], dtype=np.float32)
                vis = obs.get("visible") or []
                if vis:
                    e = min(vis, key=lambda v: (v["x"] - me["x"]) ** 2 + (v["y"] - me["y"]) ** 2)
                    mem[seat][0] = (e["x"] - me["x"]) / 65.0
                    mem[seat][1] = (e["y"] - me["y"]) / 65.0
                    mem[seat][2] = (e["z"] - me["z"]) / 3.0
                    mem[seat][4] = 1.0
                    age[seat] = 0.0
                else:
                    age[seat] = min(5.0, age[seat] + 0.05)
                mem[seat][3] = age[seat] / 5.0
                X.append(np.concatenate([base, obj, mem[seat]]))
                use = USE_MAP.get(str(aa.get("use", "none")), 0)
                Y.append([float(np.clip(aa.get("yaw_rate") or 0.0, -1, 1)),
                          float(np.clip(aa.get("pitch_rate") or 0.0, -1, 1)),
                          float(np.clip(aa.get("move_forward") or 0.0, -1, 1)),
                          float(np.clip(aa.get("move_right") or 0.0, -1, 1)),
                          float(bool(aa.get("fire"))), float(bool(aa.get("crouch"))), float(bool(aa.get("jump"))),
                          float(use), float(int(aa.get("weapon_slot", 1) or 0))])
                stats["kept"] += 1
                stats["fires"] += int(bool(aa.get("fire")))
                stats["plants"] += int(use == 1)
                stats["defuses"] += int(use == 2)
    return np.asarray(X, dtype=np.float32), np.asarray(Y, dtype=np.float32), stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=6)
    ap.add_argument("--batch", type=int, default=4096)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--out", default="bc_platform.pt")
    args = ap.parse_args()

    X, Y, stats = build()
    print(f"rows={stats['rows']} kept={stats['kept']} dim={X.shape[1]} "
          f"fire={100*stats['fires']/max(1,stats['kept']):.2f}% plant={stats['plants']} defuse={stats['defuses']}")
    n = len(X)
    cut = int(n * 0.95)
    Xt, Yt = torch.from_numpy(X[:cut]), torch.from_numpy(Y[:cut])
    Xv, Yv = torch.from_numpy(X[cut:]), torch.from_numpy(Y[cut:])
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    pol = PolicyNet().to(dev)
    opt = torch.optim.Adam(pol.parameters(), lr=args.lr)
    for ep in range(args.epochs):
        perm = torch.randperm(len(Xt))
        tot = 0.0
        for i in range(0, len(Xt), args.batch):
            idx = perm[i:i + args.batch]
            out = pol(Xt[idx].to(dev))
            mu = out["mu"]
            loss = F.mse_loss(mu, Yt[idx, :4].to(dev))
            loss = loss + F.binary_cross_entropy_with_logits(out["flag"], Yt[idx, 4:7].to(dev))
            loss = loss + F.cross_entropy(out["use"], Yt[idx, 7].long().to(dev))
            loss = loss + F.cross_entropy(out["slot"], Yt[idx, 8].long().to(dev))
            opt.zero_grad(); loss.backward(); opt.step()
            tot += float(loss) * len(idx)
        with torch.no_grad():
            out = pol(Xv.to(dev))
            vloss = float(F.mse_loss(out["mu"], Yv[:, :4].to(dev)))
            vfire = float(((out["flag"][:, 0] > 0).float() == Yv[:, 4].to(dev)).float().mean())
            vuse = float((out["use"].argmax(1) == Yv[:, 7].long().to(dev)).float().mean())
        print(f"  epoch {ep+1}: train_loss={tot/len(Xt):.4f} | val contMSE={vloss:.4f} fire_acc={vfire:.2f} use_acc={vuse:.2f}")
    torch.save({k: v.detach().cpu() for k, v in pol.state_dict().items()}, HERE / args.out)
    print("saved", args.out)


if __name__ == "__main__":
    main()
