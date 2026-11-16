"""A/B test the teammate-aware rules on top of the hierarchical policy.

For each rule set we run the same full 5v5 seeds and report round wins, deaths,
plants and how often each mode fires.
"""
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fps_env import Env
from hiero import HieroPolicy
from teammate_policy import teammate_mode


def run(label, rules, episodes=6, seed0=6100):
    hiero = HieroPolicy("bc2m.pt", "ppo_duel_v2.pt")
    env = Env(map_name="molo", seed=seed0, win_target=5, live_seconds=45, curriculum="full",
              terminate_on_death=False, force_carrier=False, npc_pool=("official-v2",))
    wins = losses = 0
    plants = defuses = 0
    deaths = kills = 0
    modes = Counter()
    for ep in range(episodes):
        obs, info = env.reset(seed=seed0 + ep)
        raw = info["raw"]
        while True:
            a, _ = hiero.act(obs, raw)
            if rules:
                m = teammate_mode(raw, rules)
                modes[m["mode"]] += 1
                if m["mode"] == "hold":
                    a = dict(a)
                    a["move_forward"] = 0.0
                    a["move_right"] = a.get("move_right", 0.0) * 0.5
                elif m["mode"] == "retreat":
                    a = dict(a)
                    a["move_forward"] = -0.6
            obs, r, done, info = env.step(a)
            raw = info["raw"]
            if done:
                break
        w = env.world
        wins += w.wins[env.learner_team]
        losses += w.wins[1 - env.learner_team]
        for e in w.events:
            if e.get("type") == "plant_complete_detail":
                plants += 1
            elif e.get("type") == "defuse_complete_detail":
                defuses += 1
        kills += info["kills"]; deaths += info["deaths"]
    env.close()
    total_modes = max(1, sum(modes.values()))
    dist = " ".join(f"{k}={100 * v / total_modes:.0f}%" for k, v in modes.most_common()) or "-"
    print(f"  {label:26s} rounds {wins}:{losses} (win%={100 * wins / max(1, wins + losses):4.1f}) "
          f"kills={kills:2d} deaths={deaths:3d} plants={plants:2d} defuses={defuses} | modes: {dist}")


if __name__ == "__main__":
    print("=== 完整 5v5（6 局）：队友规则消融 ===")
    run("no rules (baseline)", ())
    run("R1 hold when supported", ("R1",))
    run("R2 retreat when alone", ("R2",))
    run("R1+R2+R3 (all)", ("R1", "R2", "R3"))
