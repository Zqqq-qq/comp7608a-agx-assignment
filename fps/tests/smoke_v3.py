"""v3 smoke test: minimal legal observation, branch checks, per-call latency."""
import importlib.util
import math
import os
import sys
import time

default = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "agent", "agent.py")
target = sys.argv[1] if len(sys.argv) > 1 else default
spec = importlib.util.spec_from_file_location("agent_v3", target)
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


def check(name, got, want_key=None, want_value=None, want_absent=None):
    ok = True
    if want_key is not None:
        ok = ok and (want_key in got) and (got[want_key] == want_value)
    if want_absent is not None:
        ok = ok and (want_absent not in got or got[want_absent] is False)
    print(("PASS " if ok else "FAIL ") + name + " -> " + str(got)[:150])
    results.append(ok)


mod.init({"seed": 1, "weights_dir": ".", "contract_id": "rsi-fps-5.5",
          "seat": 0, "role": 0})

# 1. buy: no primary + enough cash -> rifle
check("buy/rifle", mod.act(obs(phase="buy", me=me(cash=4000, primary=False))),
      "buy", "ak47")

# 2. buy: low cash after a loss -> save
check("buy/save", mod.act(obs(phase="buy", me=me(cash=1200, primary=False),
                              loss_level=1)), want_absent="buy")

# 3. plant while standing
o = obs(with_map=True, me=me(x=10.0, y=10.0, bomb=True))
mod.act(o)
check("plant/stand", mod.act(o), "use", "plant")

# 4. plant while moving -> brake first
o2 = obs(me=me(x=10.0, y=10.0, vx=3.0, bomb=True))
check("plant/brake", mod.act(o2), "move_forward", 0.0)

# 5. defuse with enough time
o3 = obs(side="defend", me=me(x=10.0, y=10.0, kit=True),
         bomb={"state": "planted", "fuse_end_tick": 1000 + 60 * 20,
               "position": [10.0, 10.0, 0.0], "id": "c4"})
check("defuse/time-ok", mod.act(o3), "use", "defuse")

# 6. defuse without time -> hold
o4 = obs(side="defend", me=me(x=10.0, y=10.0, kit=True),
         bomb={"state": "planted", "fuse_end_tick": 1000 + 60 * 3,
               "position": [10.0, 10.0, 0.0], "id": "c4"})
check("defuse/time-short", mod.act(o4), want_absent="use")

# 7. combat: moving at 10 m -> no fire, brake
enemy = {"seat": 5, "team": 1, "x": 20.0, "y": 0.0, "z": 0.0,
         "yaw": 0.0, "pitch": 0.0, "crouch": False, "lean": 0,
         "parts": ["chest", "head"], "weapon": "ak47"}
o5 = obs(me=me(x=10.0, y=0.0, vx=3.0), visible=[enemy])
got = mod.act(o5)
check("combat/moving-no-fire", got, "fire", False)
check("combat/moving-brake", got, "move_forward", 0.0)

# 8. combat: standing and aimed -> fire
dz = 0.0 + 1.18 - 0.0 - 1.62
pitch_target = math.atan2(dz, 10.0)
o6 = obs(me=me(x=10.0, y=0.0, yaw=0.0, pitch=pitch_target), visible=[enemy])
check("combat/aimed-fire", mod.act(o6), "fire", True)

# 9. recovery: repeated identical position -> escape action appears
o7 = obs(me=me(x=0.0, y=0.0), round_index=1)
mod.act(o7)
escaped = False
for i in range(30):
    o7["match_tick"] = 1000 + i
    g = mod.act(o7)
    if g.get("move_right", 0.0) != 0.0 or g.get("jump"):
        escaped = True
        break
print(("PASS " if escaped else "FAIL ") + "recover/escape")
results.append(escaped)

# 10. latency
o8 = obs(me=me(x=5.0, y=5.0), round_index=2)
mod.act(o8)
t0 = time.perf_counter()
N = 500
for i in range(N):
    o8["match_tick"] = 2000 + i
    o8["round_tick"] = 600 + i
    mod.act(o8)
per = (time.perf_counter() - t0) / N * 1000
print("latency: %.3f ms/call (%d calls)" % (per, N))
results.append(per < 5.0)

print("\nresult: %d/%d" % (sum(1 for r in results if r), len(results)))
sys.exit(0 if all(results) else 1)

