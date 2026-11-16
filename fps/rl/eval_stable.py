import sys
sys.path.insert(0, ".")
from fps_env import Env
from hiero import load
from policy_net import act_one

def run(label, ckpt, curriculum="2v2", episodes=20, seed0=9300):
    pol = load(ckpt) if ckpt else None
    env = Env(map_name="molo", seed=seed0, win_target=5, live_seconds=45,
              curriculum=curriculum, npc_pool=("official-v2",))
    k = d = 0; dmg = 0.0
    for ep in range(episodes):
        obs, info = env.reset(seed=seed0 + ep)
        while True:
            if pol is not None:
                a, _, _, _ = act_one(pol, obs, deterministic=True)
            else:
                a = {"weapon_slot": 0, "move_forward": 0.5}
            obs, r, done, info = env.step(a)
            if done: break
        k += info["kills"]; d += info["deaths"]; dmg += info["damage"]
    env.close()
    print(f"  {label:26s} {curriculum:5s} ep={episodes} kills={k:3d} ({k/episodes:.2f}/ep) deaths={d:3d} ({d/episodes:.2f}/ep) K/D={k/max(1,d):5.2f}")

print("=== 2v2 vs official-v2 ===")
run("duel-PPO (reference)", "ppo_duel_v2.pt", "2v2")
run("stable best (u4)", "ppo_2v2_stable_best.pt", "2v2")
run("stable final (u5)", "ppo_2v2_stable.pt", "2v2")
print("\n=== 决斗 vs official-v2 ===")
run("duel-PPO (reference)", "ppo_duel_v2.pt", "duel")
run("stable best (u4)", "ppo_2v2_stable_best.pt", "duel")
