"""Full-match evaluation harness for stage 1-4 of the v2-distillation plan.

Reports the metrics the plan gates on:
  travelled, distance-to-site (start -> min), picks, plants, kills, deaths, damage,
  fires, hits, hit-rate by range band, round wins, faults, branch counters.

It can evaluate either a torch checkpoint (`--ckpt`, encoded by the env) or a packaged
numpy agent (`--pkg` pointing at a directory with agent.py + weights.npz), which is what
stage 4 ships.

usage:
  python eval_full.py --ckpt bc_v2.pt --maps molo --seeds 9100,9101,9102
  python eval_full.py --pkg ../pkg2 --maps molo,borgo --seeds 9200,9201
"""
import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

BANDS = [(0, 12), (12, 25), (25, 45), (45, 65)]


def _load_pkg_agent(pkg_dir, trigger_adapter=True):
    path = Path(pkg_dir).resolve() / "agent.py"
    spec = importlib.util.spec_from_file_location("pkg_agent_eval", path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    spec.loader.exec_module(mod)
    mod.init(None)
    return mod


def run_episode(env, policy_fn, use_raw):
    obs, info = env.reset(seed=env.seed)
    raw = info["raw"]
    me = env.world.players[env.learner_seat]
    start = (me["x"], me["y"])
    site = env.map.sites[0]
    d0 = math.hypot(site["center"][0] - me["x"], site["center"][1] - me["y"])
    dmin = d0
    prev = start
    travelled = 0.0
    fires = hits = heads = 0
    dmg = 0.0
    band_fires = {b: 0 for b in BANDS}
    band_hits = {b: 0 for b in BANDS}
    steps = 0
    while True:
        a = policy_fn(raw, obs) if use_raw else policy_fn(raw, obs)
        n0 = len(env.world.events)
        obs, r, done, info = env.step(a)
        raw = info["raw"]
        steps += 1
        me = env.world.players[env.learner_seat]
        travelled += math.dist(prev, (me["x"], me["y"]))
        prev = (me["x"], me["y"])
        dmin = min(dmin, math.hypot(site["center"][0] - me["x"], site["center"][1] - me["y"]))
        for e in env.world.events[n0:]:
            if e.get("player") != env.learner_seat:
                continue
            t = e.get("type")
            if t == "fire":
                fires += 1
                dist = _nearest_enemy_distance(env.world, env.learner_seat)
                if dist is not None:
                    for b in BANDS:
                        if b[0] <= dist < b[1]:
                            band_fires[b] += 1
                            break
            elif t == "hit":
                hits += 1
                dmg += e.get("hp_damage") or 0.0
                if e.get("part") == "head":
                    heads += 1
                dist = _nearest_enemy_distance(env.world, env.learner_seat)
                if dist is not None:
                    for b in BANDS:
                        if b[0] <= dist < b[1]:
                            band_hits[b] += 1
                            break
        if done:
            break
    w = env.world
    picks = sum(1 for e in w.events if e.get("type") == "pickup")
    plants = sum(1 for e in w.events if e.get("type") == "plant_complete_detail")
    defuses = sum(1 for e in w.events if e.get("type") == "defuse_complete_detail")
    me = w.players[env.learner_seat]
    return dict(
        seed=int(env.seed), steps=steps, travelled=round(travelled, 1),
        d_start=round(d0, 1), d_min=round(dmin, 1),
        picks=picks, plants=plants, defuses=defuses,
        kills=me["kills"], deaths=me["deaths"], faults=me["faults"], damage=round(dmg, 1),
        fires=fires, hits=hits, heads=heads,
        hit_rate=round(hits / fires, 3) if fires else 0.0,
        band_hit_rate={f"{a}-{b}": (round(band_hits[(a, b)] / band_fires[(a, b)], 3)
                                    if band_fires[(a, b)] else None)
                       for a, b in BANDS},
        round_wins=[int(w.wins[0]), int(w.wins[1])],
        won=int(w.wins[env.learner_team]),
    )


def _nearest_enemy_distance(world, seat):
    me = world.players[seat]
    best = None
    for q in world.players:
        if q["team"] == me["team"] or not q["alive"]:
            continue
        d = math.hypot(q["x"] - me["x"], q["y"] - me["y"])
        if best is None or d < best:
            best = d
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="", help="torch checkpoint")
    ap.add_argument("--pkg", default="", help="packaged numpy agent directory")
    ap.add_argument("--maps", default="molo")
    ap.add_argument("--seeds", default="9100,9101,9102")
    ap.add_argument("--win-target", type=int, default=5)
    ap.add_argument("--live-seconds", type=float, default=45.0)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    if not a.ckpt and not a.pkg:
        raise SystemExit("need --ckpt or --pkg")

    from fps_env import Env
    seeds = [int(s) for s in a.seeds.split(",") if s.strip()]
    maps = [m.strip() for m in a.maps.split(",") if m.strip()]

    pol = None
    pkg_mod = None
    if a.pkg:
        pkg_mod = _load_pkg_agent(a.pkg)
    else:
        from hiero import load
        from policy_net import act_one
        pol = load(a.ckpt)

    rows = []
    for m in maps:
        for seed in seeds:
            env = Env(map_name=m, seed=seed, win_target=a.win_target,
                      live_seconds=a.live_seconds, curriculum="full",
                      terminate_on_death=False, npc_pool=("official-v2",))
            if pkg_mod is not None:
                fn = lambda raw, obs, _m=pkg_mod: _m.act(raw)
                use_raw = True
            else:
                fn = lambda raw, obs, _p=pol: act_one(_p, obs, deterministic=True)[0]
                use_raw = False
            row = run_episode(env, fn, use_raw)
            row["map"] = m
            env.close()
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False))

    agg = dict(
        n=len(rows), maps=maps, seeds=seeds,
        plants=sum(r["plants"] for r in rows), picks=sum(r["picks"] for r in rows),
        kills=sum(r["kills"] for r in rows), deaths=sum(r["deaths"] for r in rows),
        damage=round(sum(r["damage"] for r in rows), 1),
        fires=sum(r["fires"] for r in rows), hits=sum(r["hits"] for r in rows),
        travelled=round(sum(r["travelled"] for r in rows), 1),
        won=sum(r["won"] for r in rows),
        faults=sum(r["faults"] for r in rows),
        d_min_mean=round(float(np.mean([r["d_min"] for r in rows])), 1),
    )
    agg["hit_rate"] = round(agg["hits"] / agg["fires"], 3) if agg["fires"] else 0.0
    print("SUMMARY", json.dumps(agg, ensure_ascii=False))
    if a.out:
        Path(a.out).write_text(json.dumps({"rows": rows, "summary": agg}, ensure_ascii=False, indent=1),
                               encoding="utf-8")
        print("wrote", a.out)


if __name__ == "__main__":
    main()
