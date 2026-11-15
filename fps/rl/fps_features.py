"""Observation -> feature vector and model output -> action, for the FPS Lab BC model.

Only legal observation fields are used (no omniscient replay data). The encoder is
shared by the data collector and the agent that runs inside the lab, so training and
inference cannot drift apart.
"""
import math

FEATURE_DIM = 56

PHASES = ["buy", "live", "post"]
USES = ["none", "plant", "defuse", "pickup"]
BOMB_STATES = ["world", "carried", "planted", "unknown"]
SLOTS = [0, 1, 2]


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
    """Return a fixed-length list of floats (FEATURE_DIM)."""
    me = obs.get("me") or {}
    bomb = obs.get("bomb") or {}
    v = []
    # --- self state ---
    v += [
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
    # --- phase / clock ---
    phase = obs.get("phase", "live")
    v += [1.0 if phase == p else 0.0 for p in PHASES]
    v += [
        _f(obs.get("round_tick"), 6900.0),
        _f(obs.get("round_index"), 24.0),
        _f(obs.get("phase_remaining_ticks"), 6900.0),
        1.0 if obs.get("side") == "attack" else 0.0,
    ]
    # --- teams ---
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
    # --- nearest visible enemy (legal observation only) ---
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
    # second-nearest enemy distance only (coarse)
    if len(vis) > 1:
        me_pos = (me.get("x") or 0.0, me.get("y") or 0.0)
        ds = sorted(math.hypot((t.get("x") or 0) - me_pos[0], (t.get("y") or 0) - me_pos[1]) for t in vis)
        v.append(_f(ds[1], 65.0))
    else:
        v.append(1.0)
    # --- bomb ---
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
    # pad / truncate to fixed length
    if len(v) < FEATURE_DIM:
        v += [0.0] * (FEATURE_DIM - len(v))
    return v[:FEATURE_DIM]


def label(action):
    """Turn an applied action dict into supervised targets."""
    a = action or {}
    cont = [_f(a.get("move_forward", 0.0)), _f(a.get("move_right", 0.0)),
            _f(a.get("yaw_rate", 0.0)), _f(a.get("pitch_rate", 0.0))]
    flags = [1.0 if a.get("fire") else 0.0, 1.0 if a.get("crouch") else 0.0,
             1.0 if a.get("reload") else 0.0]
    use = a.get("use", "none")
    use_idx = USES.index(use) if use in USES else 0
    slot = int(a.get("weapon_slot", 1) or 0)
    slot = slot if slot in SLOTS else 1
    return cont, flags, use_idx, slot


def decode(cont, flags, use_idx, slot_idx):
    """Model outputs -> action dict accepted by fpslab.actions.validate()."""
    a = {
        "move_forward": float(max(-1.0, min(1.0, cont[0]))),
        "move_right": float(max(-1.0, min(1.0, cont[1]))),
        "yaw_rate": float(max(-1.0, min(1.0, cont[2]))),
        "pitch_rate": float(max(-1.0, min(1.0, cont[3]))),
        "fire": bool(flags[0] > 0.5),
        "crouch": bool(flags[1] > 0.5),
        "reload": bool(flags[2] > 0.5),
        "use": USES[int(use_idx)],
        "weapon_slot": int(SLOTS[int(slot_idx)]),
    }
    return a
