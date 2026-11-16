"""PPO trainer for the FPS Lab env.

Rollout collection runs on CPU in N worker processes; the policy update runs on the
GPU (RTX 5060 Ti / sm_120). Nothing here touches AGX: every number is local.

usage:
  python train_ppo.py --updates 20 --workers 10 --episodes-per-worker 1
"""
import argparse
import json
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("PYTHONPATH", str(HERE.parent / "pylibs"))

ENV_CFG = dict(map_name="molo", win_target=3, live_seconds=45.0,
               npc_pool=("official-v2", "baseline", "cautious"), terminate_on_death=True)


def make_cfg(curriculum="full", duel_gap=6.0):
    cfg = dict(ENV_CFG)
    cfg["curriculum"] = curriculum
    cfg["duel_gap"] = duel_gap
    if curriculum == "duel":
        cfg["win_target"] = 5
    return cfg


# ---------------------------------------------------------------- rollout worker
def collect(args):
    import sys as _sys
    from pathlib import Path as _P
    _sys.path.insert(0, str(_P(__file__).resolve().parent))
    import numpy as _np
    import torch as _torch
    from fps_env import Env
    from policy_net import PolicyNet, act_one

    weights_path, seed, episodes, cfg = args
    pol = PolicyNet()
    pol.load_state_dict(_torch.load(weights_path, map_location="cpu", weights_only=True))
    pol.eval()
    env = Env(seed=seed, **cfg)

    OBS, ACT, LGP, VAL, REW, DONE, HEADS, WTS = [], [], [], [], [], [], [], []
    stats = dict(episodes=0, wins=0, decisions=0, ret=0.0, kills=0, deaths=0, damage=0.0)
    for ep in range(episodes):
        obs, info = env.reset(seed=seed + ep * 7)
        ep_ret = 0.0
        while True:
            a, act_vec, lp, val = act_one(pol, obs, deterministic=False)
            nobs, r, done, info = env.step(a)
            OBS.append(obs); ACT.append(act_vec); LGP.append(lp); VAL.append(val)
            REW.append(r); DONE.append(1.0 if done else 0.0)
            h = info.get("heads") or {}
            w = info.get("weights") or {}
            HEADS.append([h.get(k, 0.0) for k in ("dmg", "obj", "surv", "win")])
            WTS.append([w.get(k, 1.0) for k in ("dmg", "obj", "surv", "win")])
            ep_ret += r
            obs = nobs
            if done:
                break
        stats["episodes"] += 1
        stats["decisions"] += info["decisions"]
        stats["ret"] += ep_ret
        stats["kills"] += info["kills"]; stats["deaths"] += info["deaths"]
        stats["damage"] += info["damage"]
        w = info.get("wins")
        if w and w[0] > w[1]:
            stats["wins"] += 1
    env.close()
    return dict(
        obs=_np.asarray(OBS, dtype=_np.float32), act=_np.asarray(ACT, dtype=_np.float32),
        logp=_np.asarray(LGP, dtype=_np.float32), val=_np.asarray(VAL, dtype=_np.float32),
        rew=_np.asarray(REW, dtype=_np.float32), done=_np.asarray(DONE, dtype=_np.float32),
        heads=_np.asarray(HEADS, dtype=_np.float32).reshape(-1, 4),
        wts=_np.asarray(WTS, dtype=_np.float32).reshape(-1, 4),
        stats=stats,
    )


# ---------------------------------------------------------------- gae + ppo loss
def gae_heads(heads, val, done, gamma=0.995, lam=0.95):
    """Per-head GAE. val/heads are (T,4); returns (adv (T,4), ret (T,4))."""
    T = len(heads)
    adv = np.zeros_like(heads); ret = np.zeros_like(heads)
    last = np.zeros(4, dtype=np.float32)
    for t in reversed(range(T)):
        nnt = 1.0 - done[t]
        nv = val[t + 1] if (t + 1 < T and nnt > 0) else np.zeros(4, dtype=np.float32)
        delta = heads[t] + gamma * nv * nnt - val[t]
        last = delta + gamma * lam * nnt * last
        adv[t] = last
    return adv, adv + val

def gae(rew, val, done, gamma=0.995, lam=0.95):
    adv = np.zeros_like(rew)
    last = 0.0
    for t in reversed(range(len(rew))):
        nv = 0.0 if done[t] else (val[t + 1] if t + 1 < len(rew) else 0.0)
        nnt = 1.0 - done[t]
        delta = rew[t] + gamma * nv * nnt - val[t]
        last = delta + gamma * lam * nnt * last
        adv[t] = last
    return adv, adv + val


def evaluate_policy(pol, env_cfg, episodes, seed0=9500):
    """Deterministic evaluation against a FIXED anchor opponent (default official-v2)."""
    import torch as _t
    from fps_env import Env as _Env
    from policy_net import act_one as _act

    dev = next(pol.parameters()).device
    pol.to("cpu")                      # env observations are CPU tensors
    cfg = dict(env_cfg)
    cfg["npc_pool"] = tuple(x for x in cfg.get("npc_pool", ()) if not str(x).startswith("ppo:")) or ("official-v2",)
    env = _Env(seed=seed0, **cfg)
    k = d = 0
    wins = rounds = 0
    for ep in range(episodes):
        obs, info = env.reset(seed=seed0 + ep)
        while True:
            a, _, _, _ = _act(pol, obs, deterministic=True)
            obs, r, done, info = env.step(a)
            if done:
                break
        k += info["kills"]; d += info["deaths"]
        w = env.world.wins if env.world else [0, 0]
        wins += w[env.learner_team]
        rounds += w[0] + w[1]
    env.close()
    pol.to(dev)
    return dict(kills=k, deaths=d, wins=wins, rounds=rounds,
                score=(k - d) + 0.5 * (wins / max(1, rounds)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--updates", type=int, default=20)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--episodes-per-worker", type=int, default=1)
    ap.add_argument("--epochs", type=int, default=4)
    ap.add_argument("--minibatch", type=int, default=1024)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--clip", type=float, default=0.2)
    ap.add_argument("--entropy", type=float, default=0.01)
    ap.add_argument("--value-coef", type=float, default=0.5)
    ap.add_argument("--out", default="ppo_ckpt.pt")
    ap.add_argument("--log", default="ppo_log.jsonl")
    ap.add_argument("--curriculum", default="full")
    ap.add_argument("--npc-pool", default="")
    ap.add_argument("--init", default="")
    ap.add_argument("--eval-every", type=int, default=0)
    ap.add_argument("--eval-episodes", type=int, default=4)
    ap.add_argument("--eval-npc", default="official-v2")
    ap.add_argument("--value-lr", type=float, default=1e-4)
    ap.add_argument("--scale-rewards", type=int, default=1)
    ap.add_argument("--value-delta", type=float, default=1.0)
    ap.add_argument("--patience", type=int, default=3)
    ap.add_argument("--duel-gap", type=float, default=6.0)
    ap.add_argument("--duel-gap-range", default="")
    ap.add_argument("--stagger2", type=float, default=0.0)
    a = ap.parse_args()

    import torch
    from policy_net import PolicyNet, logprob_of, entropy_of, act_one

    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"torch {torch.__version__} | device {dev}")
    if dev.type == "cuda":
        p = torch.cuda.get_device_properties(0)
        print(f"  {p.name} sm_{p.major}{p.minor} | {p.total_memory/2**30:.1f} GiB")

    pol = PolicyNet().to(dev)
    if a.init:
        sd = torch.load(a.init, map_location="cpu", weights_only=True)
        if sd.get("value.weight") is not None and sd["value.weight"].shape[0] != 4:
            reps = 4 // max(1, sd["value.weight"].shape[0])
            sd["value.weight"] = sd["value.weight"].repeat(reps, 1)[:4]
            sd["value.bias"] = sd["value.bias"].repeat(reps)[:4]
        missing, unexpected = pol.load_state_dict(sd, strict=False)
        print(f"init from {a.init} | missing={len(missing)} unexpected={len(unexpected)}")
    value_params = [pol.value.weight, pol.value.bias]
    value_ids = {id(x) for x in value_params}
    policy_params = [x for x in pol.parameters() if id(x) not in value_ids]
    opt = torch.optim.Adam([
        {"params": policy_params, "lr": a.lr},
        {"params": value_params, "lr": a.value_lr},
    ])
    scale_path = HERE / "_reward_scales.json"
    if scale_path.exists():
        scales = json.loads(scale_path.read_text())
    else:
        scales = {"dmg": 1.0, "obj": 1.0, "surv": 1.0, "win": 1.0}
    print("reward scales:", scales)
    weights_tmp = HERE / "_weights_for_workers.pt"
    logf = open(HERE / a.log, "a", encoding="utf-8")
    best_score = -1e9
    vloss_hist = []
    vf_acc = [0.0, 0]
    best_path = str(HERE / (a.out.replace('.pt', '_best.pt')))

    ENV = make_cfg(a.curriculum, a.duel_gap)
    if a.duel_gap_range:
        lo, hi = [float(x) for x in a.duel_gap_range.split("-")]
        ENV["duel_gap_range"] = (lo, hi)
    if a.stagger2:
        ENV["stagger2"] = a.stagger2
    if a.npc_pool:
        ENV["npc_pool"] = tuple(a.npc_pool.split(","))
    print("env cfg:", ENV)
    jobs = [(str(weights_tmp), 2000 + i * 131, a.episodes_per_worker, ENV) for i in range(a.workers)]
    pool = ProcessPoolExecutor(max_workers=a.workers)
    t_start = time.perf_counter()
    try:
        for upd in range(1, a.updates + 1):
            torch.save({k: v.detach().cpu() for k, v in pol.state_dict().items()}, weights_tmp)
            t0 = time.perf_counter()
            results = list(pool.map(collect, jobs))
            t_collect = time.perf_counter() - t0

            obs = np.concatenate([r["obs"] for r in results])
            act = np.concatenate([r["act"] for r in results])
            logp = np.concatenate([r["logp"] for r in results])
            val = np.concatenate([r["val"] for r in results])
            heads = np.concatenate([r["heads"] for r in results])
            wts = np.concatenate([r["wts"] for r in results])
            if val.ndim == 1:      # backwards compatibility with scalar-valued workers
                val = np.repeat(val[:, None], 4, axis=1)

            rew = np.concatenate([r["rew"] for r in results])
            done = np.concatenate([r["done"] for r in results])
            n = len(obs)
            stats = {k: sum(r["stats"][k] for r in results) for k in results[0]["stats"]}

            # 1) per-head reward scaling (EMA of batch std), stabilises value targets
            batch_std = heads.std(axis=0) + 1e-6
            if a.scale_rewards:
                for i, key in enumerate(("dmg", "obj", "surv", "win")):
                    scales[key] = float(0.9 * scales[key] + 0.1 * max(1e-3, batch_std[i]))
            else:
                for key in ("dmg", "obj", "surv", "win"):
                    scales[key] = 1.0
            heads = heads / np.asarray([scales[k] for k in ("dmg", "obj", "surv", "win")], dtype=np.float32)
            val = val / np.asarray([scales[k] for k in ("dmg", "obj", "surv", "win")], dtype=np.float32)
            adv_h, ret = gae_heads(heads, val, done)
            adv = (adv_h * wts).sum(axis=1)
            adv_t = torch.as_tensor(adv, device=dev, dtype=torch.float32)
            adv_t = (adv_t - adv_t.mean()) / (adv_t.std() + 1e-8)
            obs_t = torch.as_tensor(obs, device=dev)
            act_t = torch.as_tensor(act, device=dev)
            logp_t = torch.as_tensor(logp, device=dev)
            ret_t = torch.as_tensor(ret, device=dev, dtype=torch.float32)

            t1 = time.perf_counter()
            idx = np.arange(n)
            for _ in range(a.epochs):
                np.random.shuffle(idx)
                for s in range(0, n, a.minibatch):
                    b = idx[s:s + a.minibatch]
                    out = pol(obs_t[b])
                    lp = logprob_of(out, act_t[b])
                    ratio = torch.exp(lp - logp_t[b])
                    s1 = ratio * adv_t[b]
                    s2 = torch.clamp(ratio, 1 - a.clip, 1 + a.clip) * adv_t[b]
                    pg = -torch.min(s1, s2).mean()
                    vf = torch.nn.functional.huber_loss(out["value"], ret_t[b], delta=a.value_delta)
                    ent = entropy_of(out).mean()
                    loss = pg + a.value_coef * vf - a.entropy * ent
                    vf_acc[0] += float(vf.detach()); vf_acc[1] += 1
                    opt.zero_grad(set_to_none=True)
                    loss.backward()
                    torch.nn.utils.clip_grad_norm_(pol.parameters(), 0.5)
                    opt.step()
            t_train = time.perf_counter() - t1

            row = dict(update=upd, steps=n, collect_s=round(t_collect, 1), train_s=round(t_train, 1),
                       episodes=stats["episodes"], wins=stats["wins"],
                       winrate=round(stats["wins"] / max(1, stats["episodes"]), 3),
                       mean_ret=round(stats["ret"] / max(1, stats["episodes"]), 2),
                       kills=stats["kills"], deaths=stats["deaths"], damage=round(stats["damage"], 1),
                       loss=round(float(loss.detach()), 4),
                       vloss=round(vf_acc[0] / max(1, vf_acc[1]), 4),
                       total_s=round(time.perf_counter() - t_start, 1))
            vf_acc[0], vf_acc[1] = 0.0, 0
            if a.eval_every and (upd % a.eval_every == 0 or upd == a.updates):
                ev = evaluate_policy(pol, ENV, a.eval_episodes)
                row.update(eval_kills=ev["kills"], eval_deaths=ev["deaths"],
                           eval_wins=ev["wins"], eval_score=round(ev["score"], 3))
                if ev["score"] > best_score:
                    best_score = ev["score"]
                    torch.save({k: v.detach().cpu() for k, v in pol.state_dict().items()}, best_path)
                    row["saved_best"] = True
                print(json.dumps(row, ensure_ascii=False), flush=True)
            else:
                print(json.dumps(row, ensure_ascii=False), flush=True)
            logf.write(json.dumps(row) + "\n"); logf.flush()
            scale_path.write_text(json.dumps(scales), encoding="utf-8")
            vloss_hist.append(float(row['vloss']))
            if len(vloss_hist) > a.patience and a.patience > 0:
                recent = vloss_hist[-a.patience:]
                if recent[-1] > recent[0] * 3.0 and recent[-1] > 50.0:
                    print(f"early stop: value loss growing {recent[0]:.2f} -> {recent[-1]:.2f}", flush=True)
                    break
            if upd % 5 == 0:
                torch.save({k: v.detach().cpu() for k, v in pol.state_dict().items()}, HERE / a.out)
    finally:
        pool.shutdown(wait=False)
        logf.close()
    torch.save({k: v.detach().cpu() for k, v in pol.state_dict().items()}, HERE / a.out)
    print("saved", HERE / a.out)


if __name__ == "__main__":
    main()
