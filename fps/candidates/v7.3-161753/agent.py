"""AGX FPS agent: numpy-only policy exported from the RL duel network.

Package layout (ZIP root):
    agent.py        <- this file
    weights.npz     <- float32 weights, loaded with numpy.load(allow_pickle=False)

Behaviour:
  * observation -> 65-dim features (56 platform features + 4 objective + 5 memory)
  * 65->256->256 tanh trunk, four heads (continuous / fire-crouch-reload / use / slot)
  * semi-automatic trigger: press only when the gun is ready, release next decision
  * objective primitive: plant when carrying the bomb inside a site, defuse when the
    bomb is planted nearby (movement frozen, conflicting actions cleared)
  * teammate rule R2: when no teammate is alive, stop pushing (back off instead)

Only legal observation fields are used.
"""
import math
import os

import numpy as np

FEATURE_DIM = 56
OBS_DIM = 65
PHASES = ["buy", "live", "post"]
USES = ["none", "plant", "defuse", "pickup"]
BOMB_STATES = ["world", "carried", "planted", "unknown"]
SLOTS = [0, 1, 2]
VIEW_RANGE = 65.0
# weapons that fire while the trigger is held; these need no manual edge
AUTOMATIC = {"m4a1", "ak47", "aug", "sg553", "famas", "galil", "mp9", "mp7", "mac10",
             "ump45", "p90", "bizon", "negev", "m249"}


# ---------------------------------------------------------------- features
def _f(x, scale=1.0, clip=10.0):
    try:
        v = float(x) / scale
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(v):
        return 0.0
    return max(-clip, min(clip, v))


def _weapon_ammo(gun):
    if not gun:
        return 0.0, 0.0, 0.0
    ammo = gun.get("ammo") or 0
    reserve = gun.get("reserve") or 0
    mag = max(1, ammo + reserve)
    return ammo / max(1, mag), (ammo / 30.0), (1.0 if gun.get("reload_until") else 0.0)


def encode(obs):
    me = obs.get("me") or {}
    bomb = obs.get("bomb") or {}
    v = [
        _f(me.get("hp"), 100.0),
        _f(me.get("armor"), 100.0),
        1.0 if me.get("helmet") else 0.0,
        _f(me.get("cash"), 16000.0),
        1.0 if me.get("alive") else 0.0,
        1.0 if me.get("crouch") else 0.0,
        _f(math.hypot(me.get("vx") or 0.0, me.get("vy") or 0.0), 6.0),
        math.sin(me.get("yaw") or 0.0),
        math.cos(me.get("yaw") or 0.0),
        _f(me.get("pitch"), 1.4),
        _f(me.get("grounded") if me.get("grounded") is not None else 1.0),
        1.0 if me.get("carrying_bomb") else 0.0,
        1.0 if me.get("has_kit") else 0.0,
        _f(me.get("blind_ticks"), 300.0),
    ]
    gun = None
    slot = int(me.get("active_slot", 1) or 0)
    weapons = me.get("weapons") or []
    if 0 <= slot < len(weapons):
        gun = weapons[slot]
    ammo_frac, ammo_abs, reloading = _weapon_ammo(gun)
    v += [ammo_frac, ammo_abs, reloading, slot / 2.0]
    phase = obs.get("phase", "live")
    v += [1.0 if phase == p else 0.0 for p in PHASES]
    v += [
        _f(obs.get("round_tick"), 6900.0),
        _f(obs.get("round_index"), 24.0),
        _f(obs.get("phase_remaining_ticks"), 6900.0),
        1.0 if obs.get("side") == "attack" else 0.0,
    ]
    alive = obs.get("alive_by_team") or [0, 0]
    team = int(obs.get("team", 0) or 0)
    ours = alive[team] if team < len(alive) else 0
    theirs = alive[1 - team] if (1 - team) < len(alive) else 0
    v += [_f(ours, 5.0), _f(theirs, 5.0)]
    mates = obs.get("teammates") or []
    v += [
        _f(sum(1 for m in mates if m.get("alive")), 4.0),
        _f(sum(m.get("cash") or 0 for m in mates), 16000.0),
    ]
    vis = obs.get("visible") or []
    v.append(_f(len(vis), 5.0))
    if vis:
        me_pos = (me.get("x") or 0.0, me.get("y") or 0.0, me.get("z") or 0.0)
        e = min(vis, key=lambda t: ((t.get("x", 0) - me_pos[0]) ** 2 + (t.get("y", 0) - me_pos[1]) ** 2))
        dx = (e.get("x") or 0.0) - me_pos[0]
        dy = (e.get("y") or 0.0) - me_pos[1]
        dz = (e.get("z") or 0.0) - me_pos[2]
        dist = max(1e-3, math.hypot(dx, dy))
        rel = (math.atan2(-dy, dx) - (me.get("yaw") or 0.0) + math.pi) % (2 * math.pi) - math.pi
        v += [
            1.0, _f(dx, 65.0), _f(dy, 65.0), _f(dz, 3.0), _f(dist, 65.0),
            math.sin(rel), math.cos(rel), 1.0 if e.get("crouch") else 0.0,
            _f(math.atan2(dz, dist), 1.4),
        ]
    else:
        v += [0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 1.0, 0.0, 0.0]
    if len(vis) > 1:
        me_pos = (me.get("x") or 0.0, me.get("y") or 0.0)
        ds = sorted(math.hypot((t.get("x") or 0) - me_pos[0], (t.get("y") or 0) - me_pos[1]) for t in vis)
        v.append(_f(ds[1], 65.0))
    else:
        v.append(1.0)
    state = bomb.get("state", "unknown")
    v += [1.0 if state == s else 0.0 for s in BOMB_STATES]
    pos = bomb.get("position")
    if pos:
        v.append(_f(math.hypot(pos[0] - (me.get("x") or 0), pos[1] - (me.get("y") or 0)), 65.0))
    else:
        v.append(1.0)
    fuse = bomb.get("fuse_end_tick")
    tick = obs.get("match_tick") or 0
    v.append(_f((fuse - tick) if fuse else 0.0, 2400.0))
    if len(v) < FEATURE_DIM:
        v += [0.0] * (FEATURE_DIM - len(v))
    return v[:FEATURE_DIM]


# ---------------------------------------------------------------- network (numpy)
def _weights_path(name="weights.npz"):
    """Resolve the weights next to this file, then fall back to the CWD."""
    here = os.path.dirname(os.path.abspath(__file__))
    cand = os.path.join(here, name)
    if os.path.exists(cand):
        return cand
    return name


class Net:
    def __init__(self, path=None):
        z = np.load(path or _weights_path(), allow_pickle=False)
        self.w0, self.b0 = z["w0"], z["b0"]
        self.w1, self.b1 = z["w1"], z["b1"]
        self.wc, self.bc = z["wc"], z["bc"]
        self.wf, self.bf = z["wf"], z["bf"]
        self.wu, self.bu = z["wu"], z["bu"]
        self.ws, self.bs = z["ws"], z["bs"]

    def forward(self, x):
        h = np.tanh(x @ self.w0.T + self.b0)
        h = np.tanh(h @ self.w1.T + self.b1)
        return dict(
            mu=np.tanh(h @ self.wc.T + self.bc),
            flag=h @ self.wf.T + self.bf,
            use=h @ self.wu.T + self.bu,
            slot=h @ self.ws.T + self.bs,
        )


# ---------------------------------------------------------------- agent
class Agent:
    def __init__(self, weights=None, trigger_adapter=True):
        self.net = Net(weights)
        self.trigger_adapter = trigger_adapter
        self.mem = np.zeros(5, dtype=np.float32)
        self.age = 5.0
        self.sites = []
        self.last_fire = False
        self.prev_ammo = None
        self.last_round = -1

    # ---- helpers
    def _remember_sites(self, obs):
        m = obs.get("map")
        if isinstance(m, dict):
            self.sites = m.get("bombsites") or m.get("sites") or []

    def _site_hit(self, me):
        for s in self.sites:
            c = s.get("center") or [0, 0, 0]
            r = s.get("radius") or s.get("radius_m") or 3.0
            if math.hypot(me.get("x", 0) - c[0], me.get("y", 0) - c[1]) <= r:
                return True
        return False

    def _objective_use(self, obs):
        """Return 'plant' / 'defuse' / None when the interaction primitive should run."""
        me = obs.get("me") or {}
        bomb = obs.get("bomb") or {}
        if not me.get("alive"):
            return None
        speed = math.hypot(me.get("vx") or 0.0, me.get("vy") or 0.0)
        if (bomb.get("state") in ("held", "carried") and me.get("carrying_bomb")
                and self._site_hit(me)):
            return "plant"
        if bomb.get("state") == "planted" and obs.get("side") == "defend":
            pos = bomb.get("position")
            if pos and math.hypot(pos[0] - me.get("x", 0), pos[1] - me.get("y", 0)) <= 2.5 and speed < 1.0:
                return "defuse"
        return None

    def _teammate_mode(self, obs):
        mates = obs.get("teammates") or []
        if not any(m.get("alive") for m in mates):
            return "retreat"
        return "advance"

    def _semi_auto(self, action, obs):
        """Press only when the gun can actually fire; release on the next decision."""
        me = obs.get("me") or {}
        slot = int(me.get("active_slot", 1) or 0)
        ws = me.get("weapons") or []
        gun = ws[slot] if 0 <= slot < len(ws) else None
        if not gun or gun.get("id") == "knife":
            return action
        if gun.get("id") in AUTOMATIC:
            return action          # automatic weapons fire while held; no edge needed
        tick = obs.get("match_tick") or 0
        # the platform exposes readiness on `me`; per-weapon fields are not guaranteed
        ready_tick = max(float(me.get("shot_ready") or 0.0), float(me.get("switch_until") or 0.0),
                         float(gun.get("shot_ready") or 0.0))
        ready = ((gun.get("ammo") or 0) > 0 and not gun.get("reload_until") and tick >= ready_tick)
        ammo = int(gun.get("ammo") or 0)
        shot_happened = self.prev_ammo is not None and ammo < self.prev_ammo
        self.prev_ammo = ammo
        if shot_happened:
            action["fire"] = False          # release right after a real shot
            self.last_fire = False
        elif action.get("fire") and ready:
            action["fire"] = True
            self.last_fire = True
        else:
            action["fire"] = False
        return action

    def _features(self, obs):
        me = obs.get("me") or {}
        base = np.asarray(encode(obs), dtype=np.float32)
        bomb = obs.get("bomb") or {}
        goal = None
        if bomb.get("state") == "planted" and bomb.get("position"):
            goal = (bomb["position"][0], bomb["position"][1])
        elif self.sites:
            # match the training env: the target site rotates with the round index
            idx = int(obs.get("round_index") or 0) % len(self.sites)
            goal = (self.sites[idx]["center"][0], self.sites[idx]["center"][1])
        else:
            goal = (me.get("x", 0.0), me.get("y", 0.0))
        dx, dy = goal[0] - me.get("x", 0.0), goal[1] - me.get("y", 0.0)
        dist = math.hypot(dx, dy)
        rel = (math.atan2(-dy, dx) - (me.get("yaw") or 0.0) + math.pi) % (2 * math.pi) - math.pi
        slot = int(me.get("active_slot", 1) or 0)
        ws = me.get("weapons") or []
        gun = ws[slot] if 0 <= slot < len(ws) else None
        tick = obs.get("match_tick") or 0
        ready = 1.0 if (gun and (gun.get("shot_ready") or 0) <= tick
                        and gun.get("ammo") and not gun.get("reload_until")) else 0.0
        obj = np.asarray([math.sin(rel), math.cos(rel), min(1.0, dist / VIEW_RANGE), ready], dtype=np.float32)
        vis = obs.get("visible") or []
        if vis:
            e = min(vis, key=lambda v: (v["x"] - me.get("x", 0)) ** 2 + (v["y"] - me.get("y", 0)) ** 2)
            self.mem[0] = (e["x"] - me.get("x", 0)) / VIEW_RANGE
            self.mem[1] = (e["y"] - me.get("y", 0)) / VIEW_RANGE
            self.mem[2] = (e.get("z", 0) - me.get("z", 0)) / 3.0
            self.mem[4] = 1.0
            self.age = 0.0
        else:
            self.age = min(5.0, self.age + 0.05)
        self.mem[3] = self.age / 5.0
        return np.concatenate([base, obj, self.mem])[None, :]

    # ---- platform entry points
    def act(self, obs):
        self._remember_sites(obs)
        if obs.get("round_index") != self.last_round:
            self.last_round = obs.get("round_index")
            self.mem[:] = 0.0
            self.age = 5.0
            self.last_fire = False
            self.prev_ammo = None
        out = self.net.forward(self._features(obs))
        mu = out["mu"][0]
        flags = out["flag"][0]
        use_idx = int(np.argmax(out["use"][0]))
        slot_idx = int(np.argmax(out["slot"][0]))
        # never switch into an empty slot (slot 0 is None until a rifle is bought)
        ws_now = (obs.get("me") or {}).get("weapons") or []
        cur_slot = int((obs.get("me") or {}).get("active_slot", 1) or 0)
        want_slot = int(SLOTS[slot_idx])
        if want_slot >= len(ws_now) or ws_now[want_slot] is None:
            want_slot = cur_slot if (cur_slot < len(ws_now) and ws_now[cur_slot] is not None) else 2
            slot_idx = SLOTS.index(want_slot) if want_slot in SLOTS else 1
        action = {
            "move_forward": float(mu[0]),
            "move_right": float(mu[1]),
            "yaw_rate": float(mu[2]),
            "pitch_rate": float(mu[3]),
            "fire": bool(flags[0] > 0.0),
            "crouch": bool(flags[1] > 0.0),
            "reload": bool(flags[2] > 0.0),
            "use": USES[use_idx],
            "weapon_slot": int(SLOTS[slot_idx]),
        }
        primitive = self._objective_use(obs)
        if primitive:
            # keep the weapon actually in hand: switching slots cancels plant/defuse progress
            raw_slot = (obs.get("me") or {}).get("active_slot")
            keep_slot = 1 if raw_slot is None else int(raw_slot)   # slot 0 is legal
            action.update(use=primitive, move_forward=0.0, move_right=0.0,
                          fire=False, reload=False, jump=False,
                          weapon_slot=keep_slot)
            self.last_fire = False
            return action
        if self.trigger_adapter:
            action = self._semi_auto(action, obs)
        if self._teammate_mode(obs) == "retreat" and action["move_forward"] > 0:
            action["move_forward"] = -0.5
        return action


_AGENT = None


def init(context=None):
    global _AGENT
    _AGENT = Agent(_weights_path())


def act(observation):
    global _AGENT
    if _AGENT is None:
        _AGENT = Agent(_weights_path())
    return _AGENT.act(observation)
