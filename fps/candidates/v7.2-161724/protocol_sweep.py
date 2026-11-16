import sys, json
sys.path.insert(0, ".")
import agent as pkg

pkg.init(None)
A = [ "move_forward","move_right","yaw_rate","pitch_rate","fire","crouch","reload","use","weapon_slot" ]
ALLOWED = set(A) | {"climb","jump","duck","walk","fire_secondary","sprint","ads","zoom_level",
                    "ladder","buy","refund_item_id","drop","pickup_id","throw","throw_state","throw_mode","signal","message"}
U = {"none","plant","defuse","pickup"}

def check(a, tag):
    assert isinstance(a, dict), f"{tag}: not dict"
    extra = set(a) - ALLOWED
    assert not extra, f"{tag}: extra keys {extra}"
    for k in ("move_forward","move_right","yaw_rate","pitch_rate"):
        if k in a:
            v = a[k]
            assert type(v) is float and -1.0 <= v <= 1.0, f"{tag}: {k}={v!r} type={type(v)}"
    for k in ("fire","crouch","reload","jump","walk","ads","sprint"):
        if k in a: assert type(a[k]) is bool, f"{tag}: {k} type={type(a[k])}"
    if "use" in a: assert a["use"] in U, f"{tag}: use={a['use']!r}"
    if "weapon_slot" in a: assert type(a["weapon_slot"]) is int and a["weapon_slot"] in (0,1,2), f"{tag}: slot={a['weapon_slot']!r}"
    json.dumps(a)

n = 0
for path in ("../data/training-eef12662.jsonl", "../data/training-2d236000.jsonl"):
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            o = r.get("observation")
            if not o: continue
            check(pkg.act(o), f"{path.split('/')[-1]}:{n}")
            n += 1
print("real platform observations checked:", n)

# 边界用例
edge = [
  ("buy", {"me":{"alive":True,"weapons":[],"active_slot":1,"x":0,"y":0,"z":0,"yaw":0,"pitch":0,"vx":0,"vy":0,"hp":100},
           "phase":"buy","round_index":0,"match_tick":0,"side":"attack","team":0,"alive_by_team":[5,5],"teammates":[],"visible":[],"bomb":{"state":"unknown"}}),
  ("dead", {"me":{"alive":False,"weapons":[],"x":0,"y":0,"z":0,"yaw":0,"pitch":0},
            "phase":"live","round_index":1,"match_tick":10,"side":"defend","team":1,"alive_by_team":[4,5],"teammates":[],"visible":[],"bomb":{"state":"planted","position":[1,2,0]}}),
  ("plant", {"me":{"alive":True,"carrying_bomb":True,"weapons":[None,{"id":"pistol","ammo":20,"reserve":60}],"active_slot":1,
                   "x":54.0,"y":90.0,"z":1.2,"yaw":0,"pitch":0,"vx":0,"vy":0,"hp":100},
             "phase":"live","round_index":0,"match_tick":100,"side":"attack","team":0,"alive_by_team":[5,5],
             "teammates":[{"seat":1,"alive":True}],"visible":[],"bomb":{"state":"held"},
             "map":{"bombsites":[{"id":"A","center":[54.0,90.0,1.2],"radius":4.0}]}}),
]
for tag, o in edge:
    a = pkg.act(o)
    check(a, tag)
    print(f"  {tag}: {a.get('use')} slot={a.get('weapon_slot')} json=ok")
