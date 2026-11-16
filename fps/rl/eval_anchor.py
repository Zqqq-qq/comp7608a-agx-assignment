import sys
sys.path.insert(0, ".")
from fps_env import Env
from hiero import load
from policy_net import act_one

def run(label, ckpt, episodes=20):
    pol = load(ckpt) if ckpt else None
    env = Env(map_name="molo", seed=9200, win_target=5, live_seconds=45,
              curriculum="2v2", npc_pool=("official-v2",))
    k = d = 0; dmg = 0.0
    for ep in range(episodes):
        obs, info = env.reset(seed=9200 + ep)
        while True:
            if pol is not None:
                a, _, _, _ = act_one(pol, obs, deterministic=True)
            else:
                a = {"weapon_slot": 0, "move_forward": 0.5}
            obs, r, done, info = env.step(a)
            if done: break
        k += info["kills"]; d += info["deaths"]; dmg += info["damage"]
    env.close()
    print(f"  {label:24s} ep={episodes} kills={k:3d} ({k/episodes:.2f}/ep) deaths={d:3d} ({d/episodes:.2f}/ep) dmg={dmg:7.1f} K/D={k/max(1,d):5.2f}")

print("=== 2v2 vs official-v2（20 局，确定性）===")
run("scripted", None)
run("duel-PPO (reference)", "ppo_duel_v2.pt")
run("2v2 anchor best(u4)", "ppo_2v2_anchor_best.pt")
run("2v2 anchor final(u12)", "ppo_2v2_anchor.pt")
