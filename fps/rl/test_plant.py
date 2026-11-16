import sys
sys.path.insert(0, ".")
from fps_env import Env
from hiero import HieroPolicy

# 1) 手工 "站着安包" 验证场景本身可用
env = Env(map_name="molo", seed=11, win_target=5, live_seconds=60, curriculum="plant")
obs, info = env.reset(seed=11)
w = env.world
me = w.players[env.learner_seat]
print("stage:", me["x"], me["y"], "| carrying:", me["carrying_bomb"], "| bomb:", w.bomb["state"], w.bomb["carrier"])
steps = 0; planted = False
while True:
    a = {"weapon_slot": 0, "use": "plant", "move_forward": 0, "move_right": 0,
         "fire": False, "reload": False, "throw": "none", "throw_state": "idle", "jump": False}
    obs, r, done, info = env.step(a); steps += 1
    if env.world.bomb.get("state") == "planted":
        planted = True; break
    if done or steps > 400: break
print(f"manual stand+plant: steps={steps} planted={planted} progress={env.world.bomb.get('plant_progress')} state={env.world.bomb['state']}")
env.close()

# 2) BC 策略 + 执行器
env = Env(map_name="molo", seed=12, win_target=5, live_seconds=60, curriculum="plant")
obs, info = env.reset(seed=12)
hiero = HieroPolicy("bc2m.pt", "ppo_duel_v2.pt")
steps = 0; planted = False; uses = 0
while True:
    a, branch = hiero.act(obs, info["raw"])
    if a.get("use") == "plant": uses += 1
    obs, r, done, info = env.step(a); steps += 1
    if env.world.bomb.get("state") == "planted":
        planted = True; break
    if done or steps > 400: break
print(f"BC+executor: steps={steps} plant_actions={uses} planted={planted} progress={env.world.bomb.get('plant_progress')} state={env.world.bomb['state']}")
env.close()
