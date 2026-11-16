"""AGX FPS agent: hierarchical (navigation + combat + objective primitives), numpy only.

Package layout (ZIP root):
    agent.py              <- this file
    weights_nav.npz       <- navigation network (BC on platform logs)
    weights_combat.npz    <- combat network (staged duel training)

Branching:
    objective primitive (plant / defuse / pickup)  -> scripted rule, movement frozen
    enemy visible                                   -> combat network
    otherwise                                       -> navigation network

Goal for the 4 objective features (legal observation only):
    bomb planted with a position -> that position
    bomb on the ground with a position -> that position (so the agent walks to pick it up)
    else -> the public site for this round index
"""
import math
import os

import numpy as np

FEATURE_DIM = 56
PHASES = ["buy", "live", "post"]
USES = ["none", "plant", "defuse", "pickup"]
BOMB_STATES = ["world", "carried", "planted", "unknown"]
SLOTS = [0, 1, 2]
VIEW_RANGE = 65.0
COMBAT_RANGE = 65.0     # engage whenever something is visible
THREAT_RANGE = 8.0
HUNT_TICKS = 90          # how long a heard sound keeps steering us
YAW_SIGN = 1.0           # +1: 'left' means turn positive yaw      # enemies closer than this pre-empt objective work
AUTOMATIC = {"m4a1", "ak47", "aug", "sg553", "famas", "galil", "mp9", "mp7", "mac10",
             "ump45", "p90", "bizon", "negev", "m249"}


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
    return ammo / max(1, ammo + reserve), ammo / 30.0, (1.0 if gun.get("reload_until") else 0.0)


def encode(obs):
    me = obs.get("me") or {}
    bomb = obs.get("bomb") or {}
    v = [
        _f(me.get("hp"), 100.0), _f(me.get("armor"), 100.0), 1.0 if me.get("helmet") else 0.0,
        _f(me.get("cash"), 16000.0), 1.0 if me.get("alive") else 0.0,
        1.0 if me.get("crouch") else 0.0,
        _f(math.hypot(me.get("vx") or 0.0, me.get("vy") or 0.0), 6.0),
        math.sin(me.get("yaw") or 0.0), math.cos(me.get("yaw") or 0.0),
        _f(me.get("pitch"), 1.4),
        _f(me.get("grounded") if me.get("grounded") is not None else 1.0),
        1.0 if me.get("carrying_bomb") else 0.0, 1.0 if me.get("has_kit") else 0.0,
        _f(me.get("blind_ticks"), 300.0),
    ]
    slot = int(me.get("active_slot", 1) or 0)
    ws = me.get("weapons") or []
    gun = ws[slot] if 0 <= slot < len(ws) else None
    ammo_frac, ammo_abs, reloading = _weapon_ammo(gun)
    v += [ammo_frac, ammo_abs, reloading, slot / 2.0]
    phase = obs.get("phase", "live")
    v += [1.0 if phase == p else 0.0 for p in PHASES]
    v += [_f(obs.get("round_tick"), 6900.0), _f(obs.get("round_index"), 24.0),
          _f(obs.get("phase_remaining_ticks"), 6900.0),
          1.0 if obs.get("side") == "attack" else 0.0]
    alive = obs.get("alive_by_team") or [0, 0]
    team = int(obs.get("team", 0) or 0)
    v += [_f(alive[team] if team < len(alive) else 0, 5.0),
          _f(alive[1 - team] if (1 - team) < len(alive) else 0, 5.0)]
    mates = obs.get("teammates") or []
    v += [_f(sum(1 for m in mates if m.get("alive")), 4.0),
          _f(sum(m.get("cash") or 0 for m in mates), 16000.0)]
    vis = obs.get("visible") or []
    v.append(_f(len(vis), 5.0))
    if vis:
        me_pos = (me.get("x") or 0.0, me.get("y") or 0.0, me.get("z") or 0.0)
        e = min(vis, key=lambda t: ((t.get("x", 0) - me_pos[0]) ** 2 + (t.get("y", 0) - me_pos[1]) ** 2))
        dx, dy = (e.get("x") or 0.0) - me_pos[0], (e.get("y") or 0.0) - me_pos[1]
        dz = (e.get("z") or 0.0) - me_pos[2]
        dist = max(1e-3, math.hypot(dx, dy))
        rel = (math.atan2(-dy, dx) - (me.get("yaw") or 0.0) + math.pi) % (2 * math.pi) - math.pi
        v += [1.0, _f(dx, 65.0), _f(dy, 65.0), _f(dz, 3.0), _f(dist, 65.0),
              math.sin(rel), math.cos(rel), 1.0 if e.get("crouch") else 0.0,
              _f(math.atan2(dz, dist), 1.4)]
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
    v.append(_f((fuse - (obs.get("match_tick") or 0)) if fuse else 0.0, 2400.0))
    if len(v) < FEATURE_DIM:
        v += [0.0] * (FEATURE_DIM - len(v))
    return v[:FEATURE_DIM]


def _weights_path(name):
    here = os.path.dirname(os.path.abspath(__file__))
    cand = os.path.join(here, name)
    return cand if os.path.exists(cand) else name


class Net:
    def __init__(self, path):
        z = np.load(path, allow_pickle=False)
        self.w0, self.b0 = z["w0"], z["b0"]
        self.w1, self.b1 = z["w1"], z["b1"]
        self.wc, self.bc = z["wc"], z["bc"]
        self.wf, self.bf = z["wf"], z["bf"]
        self.wu, self.bu = z["wu"], z["bu"]
        self.ws, self.bs = z["ws"], z["bs"]

    def forward(self, x):
        h = np.tanh(x @ self.w0.T + self.b0)
        h = np.tanh(h @ self.w1.T + self.b1)
        return dict(mu=np.tanh(h @ self.wc.T + self.bc), flag=h @ self.wf.T + self.bf,
                    use=h @ self.wu.T + self.bu, slot=h @ self.ws.T + self.bs)


class Agent:
    def __init__(self, trigger_adapter=True):
        # one distilled network (navigation + combat) + scripted aiming
        self.net = Net(_weights_path("weights.npz"))
        self.trigger_adapter = trigger_adapter
        self.mem = np.zeros(5, dtype=np.float32)
        self.age = 5.0
        self.sites = []
        self.prev_ammo = None
        self.last_fire = False
        self.last_round = -1
        self.branch_counts = {"nav": 0, "combat": 0, "objective": 0, "hunt": 0}
        self.hunt_dir = None
        self.hunt_until = -1

    def _remember_sites(self, obs):
        m = obs.get("map")
        if isinstance(m, dict):
            self.sites = m.get("bombsites") or m.get("sites") or []

    def _site_of(self, me):
        for s in self.sites:
            c = s.get("center") or [0, 0, 0]
            r = s.get("radius") or 3.0
            if math.hypot(me.get("x", 0) - c[0], me.get("y", 0) - c[1]) <= r:
                return s
        return None

    def _update_hunt(self, obs):
        """Remember the last heard direction (footsteps/gunfire) for a short while."""
        tick = obs.get("match_tick") or 0
        for s in (obs.get("sounds") or []):
            if s.get("type") not in ("footstep", "gunfire"):
                continue
            d = s.get("direction")
            if d in ("left", "right", "center") and s.get("distance_band") in ("near", "mid"):
                self.hunt_dir = d
                self.hunt_until = tick + HUNT_TICKS

    def _hunt_action(self, obs):
        tick = obs.get("match_tick") or 0
        if self.hunt_dir is None or tick > self.hunt_until:
            return None
        yaw = 0.0
        if self.hunt_dir == "left":
            yaw = 0.7 * YAW_SIGN
        elif self.hunt_dir == "right":
            yaw = -0.7 * YAW_SIGN
        return {"move_forward": 0.8, "move_right": 0.0, "yaw_rate": float(yaw),
                "pitch_rate": 0.0, "fire": False, "crouch": False, "reload": False,
                "use": "none", "weapon_slot": int((obs.get("me") or {}).get("active_slot") or 1)}

    def _threat(self, obs):
        """Distance to the nearest visible enemy (None when nothing is visible)."""
        me = obs.get("me") or {}
        if me.get("blind_ticks"):
            return None
        vis = obs.get("visible") or []
        if not vis:
            return None
        return min(math.hypot(v["x"] - me.get("x", 0), v["y"] - me.get("y", 0)) for v in vis)

    def _objective(self, obs):
        """Scripted interactions: pickup / plant / defuse."""
        me = obs.get("me") or {}
        bomb = obs.get("bomb") or {}
        if not me.get("alive"):
            return None
        slot = me.get("active_slot")
        slot = 1 if slot is None else int(slot)
        base = dict(weapon_slot=slot, move_forward=0.0, move_right=0.0, yaw_rate=0.0,
                    pitch_rate=0.0, fire=False, reload=False, crouch=True, jump=False)
        # pick the bomb up when it is on the ground and we are next to it
        if bomb.get("state") == "world" and bomb.get("position") and bomb.get("id"):
            bx, by = bomb["position"][0], bomb["position"][1]
            if math.hypot(bx - me.get("x", 0), by - me.get("y", 0)) < 1.2:
                return dict(base, use="pickup", pickup_id=bomb["id"])
        if me.get("carrying_bomb") and self._site_of(me):
            return dict(base, use="plant")
        if bomb.get("state") == "planted" and bomb.get("position") and obs.get("side") == "defend":
            bx, by = bomb["position"][0], bomb["position"][1]
            if math.hypot(bx - me.get("x", 0), by - me.get("y", 0)) < 2.5:
                return dict(base, use="defuse")
        return None

    def _goal(self, obs):
        me = obs.get("me") or {}
        bomb = obs.get("bomb") or {}
        if bomb.get("state") in ("planted", "world") and bomb.get("position"):
            return bomb["position"][0], bomb["position"][1]
        if self.sites:
            idx = int(obs.get("round_index") or 0) % len(self.sites)
            c = self.sites[idx]["center"]
            return c[0], c[1]
        return me.get("x", 0.0), me.get("y", 0.0)

    def _features(self, obs):
        me = obs.get("me") or {}
        base = np.asarray(encode(obs), dtype=np.float32)
        gx, gy = self._goal(obs)
        dx, dy = gx - me.get("x", 0.0), gy - me.get("y", 0.0)
        dist = math.hypot(dx, dy)
        rel = (math.atan2(-dy, dx) - (me.get("yaw") or 0.0) + math.pi) % (2 * math.pi) - math.pi
        slot = int(me.get("active_slot", 1) or 0)
        ws = me.get("weapons") or []
        gun = ws[slot] if 0 <= slot < len(ws) else None
        tick = obs.get("match_tick") or 0
        ready = 1.0 if (gun and (gun.get("shot_ready") or 0) <= tick and gun.get("ammo")
                        and not gun.get("reload_until")) else 0.0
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

    def _trigger(self, action, obs):
        if not self.trigger_adapter:
            return action
        me = obs.get("me") or {}
        slot = int(me.get("active_slot", 1) or 0)
        ws = me.get("weapons") or []
        gun = ws[slot] if 0 <= slot < len(ws) else None
        if not gun or gun.get("id") == "knife" or gun.get("id") in AUTOMATIC:
            return action
        ammo = int(gun.get("ammo") or 0)
        shot = self.prev_ammo is not None and ammo < self.prev_ammo
        self.prev_ammo = ammo
        if shot:
            action["fire"] = False
        elif action.get("fire"):
            tick = obs.get("match_tick") or 0
            ready = (ammo > 0 and not gun.get("reload_until")
                     and tick >= float(me.get("shot_ready") or 0))
            action["fire"] = bool(ready)
        return action

    def act(self, obs):
        self._remember_sites(obs)
        me = obs.get("me") or {}
        if obs.get("round_index") != self.last_round:
            self.last_round = obs.get("round_index")
            self.mem[:] = 0.0
            self.age = 5.0
            self.prev_ammo = None
            self.last_fire = False

        self._update_hunt(obs)
        threat = self._threat(obs)
        # post-plant: hold the bomb site so defenders have to come to us
        bomb = obs.get("bomb") or {}
        if (bomb.get("state") == "planted" and obs.get("side") == "attack"
                and me.get("alive")):
            planted_at = bomb.get("position")
            if planted_at:
                dx = planted_at[0] - me.get("x", 0)
                dy = planted_at[1] - me.get("y", 0)
                dist = math.hypot(dx, dy)
                if dist > 3.0:
                    self.branch_counts["hold"] = self.branch_counts.get("hold", 0) + 1
                    yaw = (math.atan2(-dy, dx) - (me.get("yaw") or 0.0) + math.pi) % (2 * math.pi) - math.pi
                    return {"move_forward": 0.9, "move_right": 0.0,
                            "yaw_rate": float(max(-1.0, min(1.0, yaw / 0.15))),
                            "pitch_rate": 0.0, "fire": False, "crouch": False,
                            "reload": False, "use": "none",
                            "weapon_slot": int(me.get("active_slot") or 1)}
                self.branch_counts["hold"] = self.branch_counts.get("hold", 0) + 1
                return {"move_forward": 0.0, "move_right": 0.0,
                        "yaw_rate": 0.0, "pitch_rate": 0.0, "fire": False, "crouch": True,
                        "reload": False, "use": "none",
                        "weapon_slot": int(me.get("active_slot") or 1)}
        prim = None if (threat is not None and threat <= THREAT_RANGE) else self._objective(obs)
        if prim is not None:
            self.branch_counts["objective"] += 1
            return prim

        vis = obs.get("visible") or []
        engage = threat is not None and threat <= COMBAT_RANGE
        if not engage and prim is None:
            hunt = self._hunt_action(obs)
            if hunt is not None:
                self.branch_counts["hunt"] += 1
                return self._trigger(hunt, obs)
        net = self.net
        self.branch_counts["combat" if engage else "nav"] += 1

        out = net.forward(self._features(obs))
        mu = out["mu"][0]
        flags = out["flag"][0]
        use_idx = int(np.argmax(out["use"][0]))
        slot_idx = int(np.argmax(out["slot"][0]))
        ws = me.get("weapons") or []
        cur = int(me.get("active_slot", 1) or 0)
        want = int(SLOTS[slot_idx])
        if want >= len(ws) or ws[want] is None:
            want = cur if (cur < len(ws) and ws[cur] is not None) else 2
        action = {
            "move_forward": float(mu[0]), "move_right": float(mu[1]),
            "yaw_rate": float(mu[2]), "pitch_rate": float(mu[3]),
            "fire": bool(flags[0] > 0.0), "crouch": bool(flags[1] > 0.0),
            "reload": bool(flags[2] > 0.0),
            "use": USES[use_idx] if use_idx in (2, 3) else "none",
            "weapon_slot": int(want),
        }
        # --- scripted aim: geometry decides how to turn, the net decides the rest ---
        if threat is not None:
            vis = obs.get("visible") or []
            near = min(vis, key=lambda v: (v["x"] - me.get("x", 0)) ** 2 + (v["y"] - me.get("y", 0)) ** 2)
            dx, dy = near["x"] - me.get("x", 0), near["y"] - me.get("y", 0)
            dist = max(0.5, math.hypot(dx, dy))
            yaw_err = (math.atan2(-dy, dx) - (me.get("yaw") or 0.0) + math.pi) % (2 * math.pi) - math.pi
            z = near.get("z", 0) + (1.18 * (0.6 if near.get("crouch") else 1.0))
            eye = me.get("z", 0) + (0.95 if me.get("crouch") else 1.62)
            pitch_err = math.atan2(z - eye, dist) - (me.get("pitch") or 0.0)
            action["yaw_rate"] = float(max(-1.0, min(1.0, yaw_err / 0.15)))
            action["pitch_rate"] = float(max(-1.0, min(1.0, pitch_err / 0.10)))
            aligned = abs(math.degrees(yaw_err)) < 2.5 and abs(math.degrees(pitch_err)) < 2.5
            if not aligned:
                action["fire"] = False
        return self._trigger(action, obs)


_AGENT = None


def init(context=None):
    global _AGENT
    _AGENT = Agent()


def act(observation):
    global _AGENT
    if _AGENT is None:
        _AGENT = Agent()
    return _AGENT.act(observation)
