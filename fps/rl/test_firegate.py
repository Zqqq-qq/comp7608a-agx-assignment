import sys
sys.path.insert(0, ".")
from fps_env import Env
from hiero import load
from policy_net import act_one

def run(label, ckpt, gap, gate, episodes=15, seed0=9900):
    pol = load(ckpt) if ckpt else None
    env = Env(map_name="molo", seed=seed0, win_target=5, live_seconds=45,
              curriculum="duel", duel_gap=gap, terminate_on_death=True,
              fire_gate=gate, npc_pool=("official-v2",))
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
    g = "off" if gate is None else f"{gate[0]:.2f}/{gate[1]:.2f}"
    print(f"  {label:22s} gap={gap:>4} gate={g:10s} kills={k:3d} ({k/episodes:.2f}/ep) deaths={d:3d} dmg={dmg:6.0f} K/D={k/max(1,d):5.2f}")

print("=== 15 m：开火门控扫描（同一检查点，不重训）===")
for gate in [None, (0.08, 0.08), (0.04, 0.04), (0.02, 0.02)]:
    run("randgap best", "ppo_duel_randgap_best.pt", 15, gate)
print("\n=== 10 m（对照，应该都赢）===")
for gate in [None, (0.04, 0.04)]:
    run("randgap best", "ppo_duel_randgap_best.pt", 10, gate)
