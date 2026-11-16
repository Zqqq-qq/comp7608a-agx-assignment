"""Local regression for the packaged numpy agent (the exact code that ships)."""
import sys
from pathlib import Path

import argparse

_ap = argparse.ArgumentParser(add_help=False)
_ap.add_argument("--lab", default=None, help="path to tools/fpslab (for the env)")
_ap.add_argument("--pkg", default=None, help="path to the candidate package")
_ap.add_argument("--ckpt", default="ppo_duel_v2.pt")
_known, _ = _ap.parse_known_args()

HERE = Path(__file__).resolve().parent
PKG = Path(_known.pkg) if _known.pkg else HERE.parent / "pkg"
if _known.lab:
    sys.path.insert(0, str(Path(_known.lab).parent))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(PKG))
from fps_env import Env          # noqa: E402
from policy_net import act_one    # noqa: E402
from hiero import load            # noqa: E402
import agent as pkg_agent         # noqa: E402


def run(label, action_fn, mode="duel", gap=10.0, episodes=10, seed0=4100, carrier=False, env_semi=True):
    env = Env(map_name="molo", seed=seed0, win_target=3, live_seconds=45, curriculum=mode,
              duel_gap=gap, stagger2=18.0 if mode == "2v2" else None,
              terminate_on_death=False, force_carrier=carrier, npc_pool=("official-v2",),
              semi_auto_adapter=env_semi)
    k = d = 0
    plants = 0
    wins = rounds = 0
    for ep in range(episodes):
        obs, info = env.reset(seed=seed0 + ep)
        raw = info["raw"]
        while True:
            a = action_fn(obs, raw)
            obs, r, done, info = env.step(a)
            raw = info["raw"]
            if done:
                break
        w = env.world
        wins += w.wins[env.learner_team]; rounds += w.wins[0] + w.wins[1]
        plants += sum(1 for e in w.events if e.get("type") == "plant_complete_detail")
        k += info["kills"]; d += info["deaths"]
    env.close()
    print(f"  {label:34s} {mode:5s} n={episodes} kills={k:2d} deaths={d:3d} K/D={k/max(1,d):5.2f} "
          f"rounds={wins}/{rounds} plants={plants}")


if __name__ == "__main__":
    pkg_net = pkg_agent.Agent(str(PKG / "weights.npz"), trigger_adapter=False)
    torch_pol = load("ppo_duel_v2.pt")

    print("=== packaged numpy agent vs torch checkpoint (same seeds) ===")
    run("numpy agent (own trigger)", lambda o, r: pkg_net.act(r), "duel", 10.0, 10, 4100, env_semi=True)
    run("torch policy", lambda o, r: act_one(torch_pol, o, deterministic=True)[0], "duel", 10.0, 10, 4100)
    print("=== 2v2 (staggered) ===")
    run("numpy agent (own trigger)", lambda o, r: pkg_net.act(r), "2v2", 10.0, 8, 4300, env_semi=True)
    print("=== full 5v5 (agent carries) ===")
    run("numpy agent (own trigger)", lambda o, r: pkg_net.act(r), "full", 10.0, 4, 4500, carrier=True, env_semi=True)
