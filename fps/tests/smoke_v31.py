"""v3.1 smoke test: minimal legal observation, branch checks, per-call latency."""
import importlib.util
import math
import os
import sys
import time

default = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "agent", "agent.py")
target = sys.argv[1] if len(sys.argv) > 1 else default
spec = importlib.util.spec_from_file_location("agent_v31", target)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

MAP = {
    "sites": [
        {"id": "A", "center": [10.0, 10.0, 0.0], "radius": 6.0},
        {"id": "B", "center": [40.0, 40.0, 0.0], "radius": 6.0},
    ],
    "nav": {
        "nodes": [
            {"id": 0, "position": [0.0, 0.0, 0.0]},
            {"id": 1, "position": [10.0, 10.0, 0.0]},
            {"id": 2, "position": [40.0, 40.0, 0.0]},
        ],
        "edges": [
            {"from": 0, "to": 1, "kind": "walk"},
            {"from": 1, "to": 2, "kind": "walk"},
        ],
    },
}

EMPTY_GUN = {"id": "pistol", "ammo": 20, "reserve": 60, "reload_until": 0,
             "aim_punch": {"pitch": 0.0, "yaw": 0.0}}


def me(x=0.0, y=0.0, z=0.0, yaw=0.0, pitch=0.0, vx=0.0, vy=0.0, cash=4000,
       armor=0, helmet=False, ammo=30, reserve=90, kit=False, bomb=False,
       primary=True):
    return {
        "x": x, "y": y, "z": z, "yaw": yaw, "pitch": pitch,
        "vx": vx, "vy": vy, "vz": 0.0,
        "hp": 100, "armor": armor, "helmet": helmet, "cash": cash,
        "alive": True, "crouch": False, "grounded": True, "blind_ticks": 0,
        "has_kit": kit, "carrying_bomb": bomb, "stamina": 1.0,
        "weapons": [
            {"id": "ak47", "ammo": ammo, "reserve": reserve, "reload_until": 0,
             "aim_punch": {"pitch": 0.0, "yaw": 0.0}} if primary else None,
            EMPTY_GUN, None,
        ],
        "slots": [0, -1, -1], "throwables": [], "pickup_ready_tick": 0,
        "switch_until": 0, "throw_ready": True, "throwable_kinds": [],
        "active_slot": 0, "ads_progress": 0.0, "sprinting": False,
        "walk": False, "quiet": False, "duck": False, "zoom_level": 0,
        "ladder_id": None, "movement_mode": "ground", "shot_ready": True,
        "weapon_status": {}, "lean_offset": 0.0, "recoil_pitch": 0.0,
        "recoil_yaw": 0.0,
    }


def obs(**kw):
    o = {
        "rules_version": "rsi-fps-5.5", "seat": kw.get("seat", 0), "team": 0,
        "side": kw.get("side", "attack"), "role": 0,
        "map_id": "test-map", "static_schema_hash": "x",
        "match_tick": kw.get("match_tick", 1000),
        "round_index": kw.get("round_index", 0),
        "round_tick": kw.get("round_tick", 600),
        "phase": kw.get("phase", "live"),
        "phase_remaining_ticks": 1000,
        "round_wins": [0, 0], "alive_by_team": [5, 5], "attack_team": 0,
        "period": "regulation", "overtime_number": 0, "win_target": 13,
        "me": kw.get("me", me()),
        "teammates": [], "visible": kw.get("visible", []),
        "sounds": [], "heard": [],
        "bomb": kw.get("bomb", {"state": "carried", "fuse_end_tick": None,
                                "position": None, "id": "c4"}),
        "world_items": [], "messages": [], "receipts": {},
        "loss_level": kw.get("loss_level", 0),
        "buy_deadline_tick": 120,
    }
    if kw.get("with_map"):
        o["map"] = MAP
    return o


results = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("  " + str(detail)[:120] if detail else ""))
    results.append(bool(cond))


mod.init({"seed": 1, "weights_dir": ".", "contract_id": "rsi-fps-5.5",
          "seat": 0, "role": 0})

# 1-2. 经济
check("buy/rifle", mod.act(obs(phase="buy", me=me(cash=4000, primary=False))).get("buy") == "ak47")
check("buy/save", "buy" not in mod.act(obs(phase="buy", me=me(cash=1200, primary=False), loss_level=1)))

# 3. 静止安包
o = obs(with_map=True, me=me(x=10.0, y=10.0, bomb=True))
mod.act(o)
check("plant/stand", mod.act(o).get("use") == "plant")

# 4. 移动中安包 -> 先刹车
check("plant/brake", mod.act(obs(me=me(x=10.0, y=10.0, vx=3.0, bomb=True))).get("move_forward") == 0.0)

# 5. 已在安包 -> 继续，不因速度重判
o5 = obs(me=me(x=10.0, y=10.0, vx=2.0, bomb=True),
         bomb={"state": "carried", "fuse_end_tick": None, "position": None,
               "id": "c4", "plant_progress": 0.5})
check("plant/progress-continues", mod.act(o5).get("use") == "plant")

# 6. STOP_SPEED 边界：0.11 应刹车，0.08 可安包
check("threshold/0.11-brake",
      mod.act(obs(me=me(x=10.0, y=10.0, vx=0.11, bomb=True))).get("move_forward") == 0.0)
check("threshold/0.08-plant",
      mod.act(obs(me=me(x=10.0, y=10.0, vx=0.08, bomb=True))).get("use") == "plant")

# 7. 拆包：时间充足 -> defuse
o7 = obs(side="defend", me=me(x=10.0, y=10.0, kit=True),
         bomb={"state": "planted", "fuse_end_tick": 1000 + 60 * 20,
               "position": [10.0, 10.0, 0.0], "id": "c4"})
check("defuse/time-ok", mod.act(o7).get("use") == "defuse")

# 8. 拆包：已在拆（progress>0）且时间不够 -> 继续，不中断
o8 = obs(side="defend", me=me(x=10.0, y=10.0, kit=True),
         bomb={"state": "planted", "fuse_end_tick": 1000 + 60 * 3,
               "position": [10.0, 10.0, 0.0], "id": "c4", "defuse_progress": 0.6})
check("defuse/progress-continues", mod.act(o8).get("use") == "defuse")

# 9. 拆包：未开始且时间不够 -> 蹲守不拆
o9 = obs(side="defend", me=me(x=10.0, y=10.0, kit=True),
         bomb={"state": "planted", "fuse_end_tick": 1000 + 60 * 3,
               "position": [10.0, 10.0, 0.0], "id": "c4"})
check("defuse/time-short-hold", "use" not in mod.act(o9))

# 10. 交火：10 m 移动中，对准就应开火（v3 的 bug 是这里 fire=False）
enemy10 = {"seat": 5, "team": 1, "x": 20.0, "y": 0.0, "z": 0.0,
           "yaw": 0.0, "pitch": 0.0, "crouch": False, "lean": 0,
           "parts": ["chest", "head"], "weapon": "ak47"}
dz = 1.18 - 1.62
pitch_target = math.atan2(dz, 10.0)
o10 = obs(me=me(x=10.0, y=0.0, vx=3.0, pitch=pitch_target), visible=[enemy10])
got10 = mod.act(o10)
check("combat/braking-still-fires", got10.get("fire") is True, got10)
check("combat/braking-stops-move", got10.get("move_forward") == 0.0, got10)

# 11. 交火：30 m 可见敌人不得把角色钉住（v3 站桩的根因）
enemy30 = dict(enemy10, x=40.0)
o11 = obs(me=me(x=10.0, y=0.0), visible=[enemy30])
got11 = mod.act(o11)
check("combat/far-enemy-keeps-moving",
      got11.get("move_forward", 0.0) != 0.0 or got11.get("move_right", 0.0) != 0.0, got11)

# 12. 一级脱困必须是侧移，而不是继续向前顶
o12 = obs(me=me(x=0.0, y=0.0), round_index=3)
mod.act(o12)
stage1 = None
for i in range(20):
    o12["match_tick"] = 1000 + i
    g = mod.act(o12)
    if abs(g.get("move_right", 0.0)) > 0.1 and g.get("move_forward", 0.0) == 0.0:
        stage1 = g
        break
check("recover/stage1-lateral", stage1 is not None, stage1)

# 13. 耗时
o13 = obs(me=me(x=5.0, y=5.0), round_index=4)
mod.act(o13)
t0 = time.perf_counter()
N = 500
for i in range(N):
    o13["match_tick"] = 2000 + i
    o13["round_tick"] = 600 + i
    mod.act(o13)
per = (time.perf_counter() - t0) / N * 1000
print("latency: %.3f ms/call (%d calls)" % (per, N))
results.append(per < 5.0)

print("\nresult: %d/%d" % (sum(1 for r in results if r), len(results)))
sys.exit(0 if all(results) else 1)
