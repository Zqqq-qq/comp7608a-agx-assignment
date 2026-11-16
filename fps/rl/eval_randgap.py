import sys
sys.path.insert(0, ".")
from fps_env import Env
from hiero import load
from policy_net import act_one

def run(label, ckpt, gap, episodes=15, seed0=9700):
    pol = load(ckpt) if ckpt else None
    env = Env(map_name="molo", seed=seed0, win_target=5, live_seconds=45,
              curriculum="duel", duel_gap=gap, terminate_on_death=True,
              npc_pool=("official-v2",))
    k = d = 0; dmg = 0.0; vis = steps = 0
    for ep in range(episodes):
        obs, info = env.reset(seed=seed0 + ep)
        raw = info["raw"]
        while True:
            if raw.get("visible"): vis += 1
            if pol is not None:
                a, _, _, _ = act_one(pol, obs, deterministic=True)
            else:
                a = {"weapon_slot": 0, "move_forward": 0.5}
            obs, r, done, info = env.step(a); raw = info["raw"]; steps += 1
            if done: break
        k += info["kills"]; d += info["deaths"]; dmg += info["damage"]
    env.close()
    print(f"  {label:26s} gap={gap:>4} n={episodes} kills={k:3d} ({k/episodes:.2f}/ep) deaths={d:3d} ({d/episodes:.2f}/ep) K/D={k/max(1,d):5.2f} dmg={dmg:6.0f} vis%={100*vis/max(1,steps):5.1f}")

for gap in (6, 10, 15):
    print(f"=== gap {gap} m ===")
    run("6m-trained (reference)", "ppo_duel_v2.pt", gap)
    run("randomised 6-15m best", "ppo_duel_randgap_best.pt", gap)
