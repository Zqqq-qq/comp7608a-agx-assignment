import sys
sys.path.insert(0, ".")
import agent as pkg
a = pkg.Agent("weights.npz", trigger_adapter=True)
def mk(slot, state, side="attack", progress=0):
    o = {"me": {"seat":0,"x":54.0,"y":90.0,"z":1.2,"yaw":0.0,"pitch":0.0,"vx":0.0,"vy":0.0,
                "hp":100,"armor":0,"helmet":False,"cash":800,"alive":True,"crouch":False,
                "grounded":True,"carrying_bomb": state=="held","has_kit":False,"blind_ticks":0,
                "active_slot":slot,"switch_until":0,
                "weapons":[{"id":"m4a1","ammo":30,"reserve":90,"shot_ready":0,"reload_until":None},
                           {"id":"pistol","ammo":20,"reserve":60,"shot_ready":0,"reload_until":None},
                           {"id":"knife"}]},
         "phase":"live","round_tick":100,"round_index":0,"phase_remaining_ticks":2000,
         "side":side,"team":0,"alive_by_team":[5,5],
         "teammates":[{"seat":1,"alive":True,"cash":800,"zone":"A","equipment":["m4a1"]}],
         "visible":[], "bomb":{"state":state,"position":[54.0,90.0,1.2] if state=="planted" else None,
                               "fuse_end_tick":3000 if state=="planted" else None},
         "match_tick":100,"map":{"bombsites":[{"id":"A","center":[54.0,90.0,1.2],"radius":4.0}]}}
    if progress: o["bomb"]["defuse_progress"] = progress
    return o
ok = True
for slot in (0,1,2):
    r = a.act(mk(slot, "held"))
    print(f"  plant  slot={slot} -> use={r['use']} weapon_slot={r['weapon_slot']}")
    ok &= (r["use"]=="plant" and r["weapon_slot"]==slot)
    r2 = a.act(mk(slot, "planted", side="defend", progress=200))
    print(f"  defuse slot={slot} -> use={r2['use']} weapon_slot={r2['weapon_slot']}")
    ok &= (r2["use"]=="defuse" and r2["weapon_slot"]==slot)
print("ALL SLOTS PRESERVED" if ok else "FAILED")
