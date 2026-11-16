import sys
sys.path.insert(0, ".")
from fps_env import Env
from hiero import HieroPolicy, load
from policy_net import act_one

def run(label, ckpt, mode, episodes, seed0, hiero_nav=None, pool=("official-v2",), gap=10.0):
    pol = None; hiero = None
    if hiero_nav: hiero = HieroPolicy(hiero_nav, ckpt)
    elif ckpt: pol = load(ckpt)
    env = Env(map_name="molo", seed=seed0, win_target=3, live_seconds=45, curriculum=mode,
              duel_gap=gap, stagger2=18.0, terminate_on_death=False, force_carrier=True, npc_pool=pool)
    k = d = 0; clear = 0; plants = defuses = 0; vis = steps = 0; wins = 0
    for ep in range(episodes):
        obs, info = env.reset(seed=seed0 + ep)
        raw = info["raw"]
        while True:
            if raw.get("visible"): vis += 1
            if hiero is not None: a, _ = hiero.act(obs, raw)
            elif pol is not None: a, _, _, _ = act_one(pol, obs, deterministic=True)
            else: a = {"weapon_slot": 0, "move_forward": 0.5}
            obs, r, done, info = env.step(a); raw = info["raw"]; steps += 1
            if done: break
        w = env.world
        staged = list(env.staged_theirs) if env.staged_theirs else []
        if staged and all(not w.players[s]["alive"] for s in staged): clear += 1
        for e in w.events:
            if e.get("type") == "plant_complete_detail": plants += 1
            elif e.get("type") == "defuse_complete_detail": defuses += 1
        if w.wins[env.learner_team] > 0: wins += 1
        k += info["kills"]; d += info["deaths"]
    env.close()
    print(f"  {label:32s} {mode:8s} n={episodes} kills={k:3d} deaths={d:3d} K/D={k/max(1,d):5.2f} "
          f"clear={100*clear/episodes:5.1f}% wins={wins} plants={plants} vis%={100*vis/max(1,steps):5.1f}")

print("=== 3.3 课程阶梯（用决斗检查点逐级验）===")
run("duel policy", "ppo_duel_randgap_best.pt", "2v2", 12, 7100)
run("duel policy", "ppo_duel_randgap_best.pt", "site5v5", 8, 7200)
print("=== 3.5 完整对局（分层）===")
run("hiero", "ppo_duel_v2.pt", "full", 4, 7300, hiero_nav="bc2m.pt")
