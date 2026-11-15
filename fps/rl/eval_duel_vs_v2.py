import sys
sys.path.insert(0, ".")
from fps_env import Env
from hiero import HieroPolicy, load
from policy_net import act_one

def run(label, kind, nav=None, combat=None, episodes=20):
    hiero = HieroPolicy(nav, combat) if kind == "hiero" else None
    pol = load(combat) if kind == "single" else None
    env = Env(map_name="molo", seed=9000, win_target=5, live_seconds=45,
              curriculum="duel", npc_pool=("official-v2",))
    k = d = 0; dmg = 0.0; steps = 0; vis = 0
    for ep in range(episodes):
        obs, info = env.reset(seed=9000 + ep)
        raw = info["raw"]
        while True:
            if raw.get("visible"): vis += 1
            if hiero is not None:
                a, _ = hiero.act(obs, raw)
            elif pol is not None:
                a, _, _, _ = act_one(pol, obs, deterministic=True)
            else:
                a = {"weapon_slot": 0, "move_forward": 0.5}
            obs, r, done, info = env.step(a); raw = info["raw"]; steps += 1
            if done: break
        k += info["kills"]; d += info["deaths"]; dmg += info["damage"]
    env.close()
    print(f"  {label:20s} ep={episodes} kills={k:3d} ({k/episodes:.2f}/ep) deaths={d:3d} ({d/episodes:.2f}/ep) "
          f"dmg={dmg:7.1f} K/D={k/max(1,d):5.2f} vis%={100*vis/max(1,steps):5.1f}")

print("=== 决斗（6m，对手 official-v2，各 20 局）===")
run("scripted-forward", "scripted")
run("duel-PPO-only", "single", combat="ppo_duel_v2.pt")
run("BC-only", "single", combat="bc2m.pt")
run("hierarchical", "hiero", nav="bc2m.pt", combat="ppo_duel_v2.pt")
