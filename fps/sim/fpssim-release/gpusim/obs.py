"""Batched legal-observation tensors for training (GPU port of fpssim/obs.py, vectorized torch, no CUDA C++).

    from gpusim.obs import ObsStatic, GpuAudio, build_obs, decode_obs, SCHEMA, OBS_DIM
    st  = ObsStatic(static_map_dict, device)             # once per map (centre, zone landmarks, sites, map id)
    au  = GpuAudio(E, device)                            # sound emitter buffer (AudioEmitter of the CPU Arena)
    ...  every physics tick:  prev = au.snapshot(s) (before movement);  ... tick ...;  au.step(prev, s, events)
    ...  at every decision boundary (tick % 3 == 0):
    vis = gpusim.vis.visible(s, mesh, t, smoke_fn)       # bool [E,10 obs,10 tgt,3 parts]
    obs = build_obs(s, vis, st, mesh=mesh, audio=au.flush(fires), smoke_fn=smoke_fn)      # float32 [E,10,OBS_DIM]
    decode_obs(obs, e, seat, st)                          # readable nested dict (same names as fpssim.obs.build_observation)

Only legal information is read for the observer `seat` (rules: fpssim/obs.py, docs/obs.md, guide section 5): the observer's own
state, public round info, the 4 teammates' {alive, cash, zone, equipment}, enemies that `vis_parts` marks as visible (pose,
weapon id, parts only), bomb per side visibility, visible world items, and heard sounds.  Enemy hp / cash / ammo / inventory and
the position of non-visible enemies are never read into the tensor (tested by a perturbation test, gpusim/test_obs.py).

All normalisations are in the tables below (`SCHEMA` has name, start, length, description per field).  Times are encoded as the
remaining ticks relative to the current match tick, so the tensor is invariant to the absolute clock.

State keys read from `s` (SPEC names; optional keys in brackets default to the value shown):
  players [E,10]: x y z vx vy vz yaw pitch f64; alive crouch grounded bool; hp armor f64; helmet kit bool; cash; step_distance;
     movement_mode (0 ground,1 air,2 ladder,3 ladder_exit) ladder_id (-1 none) [reattach_until | mv_reattach_until 0]
     [stand_blocked | mv_stand_blocked False]
     blind_until throw_ready pickup_ready_tick; has_bomb bool; objective (0 none,1 plant,2 defuse) obj_progress;
     [walk_held | act_walk False] [nades [E,10,6] i32 (tables.UTIL_IDS order) 0]
  weapons [E,10,3]: w_wid w_ammo w_reserve w_shots w_shot_ready w_reload_until w_reload_commit w_last_shot (-1 none)
     w_reload_committed w_reload_shell w_pressed w_inacc w_rs[...,7]; active switch_until zoom [E,10]
  match [E]: tick [t0] round_index round_start_tick live_end post_end phase(0 buy 1 live 2 post 3 finished) attack_team;
     round_wins loss_level [E,2]; bomb_state (0 held 1 world 2 planted 3 defused 4 exploded) bomb_carrier (-1) bomb_pos [E,3]
     bomb_fuse_end (<=0 none) bomb_duration [bomb_site (-1 none; else nearest site)] [overtime_number] [win_target]
  world items [E,K]: [wi_valid wi_kind (index into tables.WEAPON_IDS) wi_pos [E,K,3]]  (absent -> no items)
"""
import math
import re
import numpy as np
import torch
import torch.nn.functional as F

from .tables import WEAPON_IDS, UTIL_IDS

W = len(WEAPON_IDS)
NU = len(UTIL_IDS)
KNIFE = WEAPON_IDS.index('knife')
MAP_IDS = ['dust2-cs2-v54', 'mirage-cs2-v54', 'borgo-r3-v54', 'molo-r3-v54', 'nevaio-r3-v54']

EYE_STAND, EYE_CROUCH = 1.62, 0.95
HALF_H, HALF_V = math.radians(55.0), math.radians(45.0)

# ---------------------------------------------------------------------------------------------- normalisation scales
POS = 100.0            # (p - map centre) / 100 m
VEL = 10.0             # m/s
REL = 50.0             # view-frame relative offsets, m
DIST = 100.0           # m
CASH = 16000.0
TICK = 200000.0        # match tick
RTICK = 7560.0         # round tick / phase remaining (buy 360 + live 6900 + post 300)
SEC = 60.0             # timers (shot_ready, reload, switch, throw_ready ...) in seconds
BLIND = 300.0          # blind ticks
FUSE = 2400.0          # bomb fuse ticks
PROG = 600.0           # plant / defuse progress and duration (ticks)
ANG = 10.0             # punch / view punch angles (rad) scale
INACC = 20.0           # inaccuracy (rad) scale
SHOTS = 30.0
SINCE = 600.0          # ticks since last shot (clipped at SINCE_CLIP ticks)
SINCE_CLIP = 6000
AMMO, RESERVE = 100.0, 200.0

NZ, NEN, NTM, NITEM, NSND, CAP = 4, 5, 4, 6, 8, 96
# sound kinds that can reach `sounds` (fpssim.obs.HEARD_BY_OTHERS | HEARD_BY_SELF); gunshots, draw, grenade_thrown, plant / defuse start never do
SOUND_KINDS = ['footstep', 'jump', 'land_soft', 'land_hard', 'reload', 'grenade_bounce', 'bomb_planted', 'bomb_defused', 'bomb_exploded',
               'bomb_beep', 'bomb_beep_fast', 'fire_started', 'fire_ambient']
DIRS = ['self', 'unknown', 'left', 'right', 'center']
BANDS = ['self', 'unknown', 'near', 'mid', 'far']
PHASES = ['buy', 'live', 'post', 'finished']
MODES = ['ground', 'air', 'ladder', 'ladder_exit']
BOMB_STATES = ['held', 'world', 'planted', 'defused', 'exploded', 'unknown']
NK = len(SOUND_KINDS)

# ---------------------------------------------------------------------------------------------- schema
_ROUND = [
    ('map', 5, 'one-hot map id (dust2, mirage, borgo, molo, nevaio)'),
    ('match_tick', 1, 'match_tick / 2e5'),
    ('round_index', 1, 'round_index / 24'),
    ('round_tick', 1, 'ticks since round start / 7560'),
    ('phase', 4, 'one-hot buy, live, post, finished'),
    ('phase_remaining', 1, 'phase_remaining_ticks / 7560'),
    ('team', 1, 'own team (0/1)'),
    ('seat', 5, 'one-hot own seat index inside the team'),
    ('side_attack', 1, '1 if own team attacks (side == attack)'),
    ('round_wins', 2, '(own, enemy) round wins / 13'),
    ('alive', 2, '(own, enemy) alive count / 5'),
    ('loss_level', 1, 'own loss_level / 5'),
    ('overtime', 1, '1 if period != regulation'),
    ('overtime_number', 1, 'overtime_number / 10'),
    ('win_target', 1, 'win_target / 13'),
    ('buy_remaining', 1, '(buy_deadline_tick - match_tick) / 1860 (negative once the deadline has passed)'),
]
_ME = [
    ('pos', 3, '(x,y,z) - map centre, / 100 m'),
    ('yaw', 2, '(sin, cos) of yaw'),
    ('pitch', 1, 'pitch / (pi/2)'),
    ('vel', 3, '(vx,vy,vz) / 10 m/s'),
    ('vel_view', 2, '(forward, right) horizontal velocity in the view frame / 10'),
    ('hp', 1, 'hp / 100'), ('armor', 1, 'armor / 100'), ('helmet', 1, 'helmet flag'), ('has_kit', 1, 'defuse kit flag'),
    ('cash', 1, 'cash / 16000'), ('alive', 1, 'alive'), ('crouch', 1, 'crouch'), ('grounded', 1, 'grounded'),
    ('walk', 1, 'walk held (= me.walk = me.quiet)'), ('stand_blocked', 1, 'stand_blocked'),
    ('active', 3, 'one-hot active_slot'), ('zoom', 3, 'one-hot zoom_level (0,1,2); ads_progress = zoom>0'),
    ('movement_mode', 4, 'one-hot ground, air, ladder, ladder_exit'),
    ('ladder_id', 1, '(ladder_id + 1) / 64 (0 = none)'),
    ('reattach_rem', 1, 'ticks until reattach_until / 60'),
    ('pickup_rem', 1, 'ticks until pickup_ready_tick / 60'), ('switch_rem', 1, 'ticks until switch_until / 60'),
    ('throw_rem', 1, 'ticks until throw_ready / 60'), ('blind_rem', 1, 'blind_ticks / 300'),
    ('throwables', NU, 'count of (hegrenade, flashbang, smokegrenade, molotov, incgrenade, decoy) / 2'),
    ('carrying_bomb', 1, 'carrying_bomb'),
]
_WEAP = [
    ('present', 1, 'slot holds a weapon'), ('id', W, 'one-hot weapon id (tables.WEAPON_IDS)'),
    ('ammo', 1, 'ammo / 100'), ('reserve', 1, 'reserve / 200'), ('shot_ready', 1, 'ticks until shot_ready / 60'),
    ('reloading', 1, 'reload_until is set'), ('reload_rem', 1, 'ticks until reload_until / 60'),
    ('commit_rem', 1, 'ticks until reload_state.commit / 60'), ('committed', 1, 'reload_state.committed'),
    ('shell', 1, 'reload_state.shell'), ('shots', 1, 'shots / 30'),
    ('has_last_shot', 1, 'last_shot is set'), ('since_shot', 1, 'min(ticks since last_shot, 6000) / 600'),
    ('punch_index', 1, 'aim_punch.index / 64'), ('punch', 2, '(pitch, yaw) aim punch * 10 rad (= recoil_pitch/yaw)'),
    ('punch_vel', 2, '(velPitch, velYaw) rad/s'), ('view_punch', 2, '(viewPitch, viewYaw) * 10 rad'),
    ('inaccuracy', 1, 'inaccuracy * 20 rad'), ('pressed', 1, 'trigger_state.pressed'),
]
_ENEMY = [
    ('valid', 1, 'slot holds a visible enemy (slots sorted by distance, nearest first)'),
    ('seat', 5, 'one-hot enemy seat index inside the enemy team'),
    ('pos', 3, 'enemy (x,y,z) - map centre, / 100'), ('rel', 3, '(forward, right, up) offset from own feet in own view frame / 50'),
    ('dist', 1, 'distance / 100'), ('yaw', 2, '(sin, cos) enemy yaw'), ('pitch', 1, 'enemy pitch / (pi/2)'),
    ('crouch', 1, 'enemy crouch'), ('weapon', W, 'one-hot appearance weapon id (active weapon)'),
    ('movement_mode', 4, 'one-hot enemy movement_mode'), ('parts', 3, 'visible parts (head, chest, abdomen)'),
]
_TEAM = [
    ('seat', 5, 'one-hot teammate seat index inside the team'), ('alive', 1, 'alive'), ('cash', 1, 'cash / 16000'),
    ('zone', NZ, 'one-hot nearest route landmark (ObsStatic.zone_names; zeros for none)'),
    ('weapons', W, 'multi-hot weapon ids carried (equipment, knife excluded; zeros when dead)'),
    ('throwables', NU, 'throwable counts / 2 (zeros when dead)'), ('armor', 1, 'armor > 0 (equipment)'),
    ('helmet', 1, 'helmet (equipment)'), ('kit', 1, 'defusekit (equipment)'),
]
_BOMB = [
    ('state', 6, 'one-hot shown state: held, world, planted, defused, exploded, unknown'),
    ('known', 1, 'id/carrier/position/site are given (own team attacks, or bomb / carrier visible)'),
    ('fuse_valid', 1, 'fuse_end_tick is not null'), ('fuse_rem', 1, '(fuse_end_tick - match_tick) / 2400'),
    ('carrier', 10, 'one-hot carrier seat (known and carried)'), ('carrier_me', 1, 'carrier is the observer'),
    ('has_pos', 1, 'position given'), ('pos', 3, 'bomb position - map centre, / 100'),
    ('rel', 3, 'bomb offset in own view frame / 50'), ('dist', 1, 'distance to bomb / 100'),
    ('site', NZ, 'one-hot site (ObsStatic.site_names), zeros when null'),
    ('is_planter', 1, 'observer is planting (plant_progress given)'), ('plant_progress', 1, 'plant progress ticks / 600'),
    ('is_defuser', 1, 'observer is defusing (defuse_progress/duration given)'), ('defuse_progress', 1, 'ticks / 600'),
    ('defuse_duration', 1, 'ticks / 600'),
]
_ITEM = [
    ('valid', 1, 'slot holds a visible world item (nearest first)'), ('kind', W, 'one-hot weapon id of the item'),
    ('pos', 3, 'item (x,y,z) - map centre, / 100'), ('rel', 3, 'offset in own view frame / 50'), ('dist', 1, 'distance / 100'),
]
_SOUND = [
    ('valid', 1, 'slot holds a heard sound (emission order)'), ('kind', NK, 'one-hot sound type (SOUND_KINDS)'),
    ('dir', 5, 'one-hot direction: self, unknown, left, right, center'),
    ('band', 5, 'one-hot distance_band: self, unknown, near, mid, far'),
]


class _Layout:
    def __init__(self):
        self.items = []
        self.off = {}
        self.n = 0

    def add(self, name, n, desc):
        self.off[name] = (self.n, n)
        self.items.append((name, self.n, n, desc))
        self.n += n

    def group(self, prefix, spec, count=1):
        for k in range(count):
            pre = prefix if count == 1 else '%s%d' % (prefix, k)
            for name, n, desc in spec:
                self.add('%s.%s' % (pre, name), n, desc)

    def sl(self, name):
        a, n = self.off[name]
        return slice(a, a + n)


_L = _Layout()
_L.group('rd', _ROUND)
_L.group('me', _ME)
for _k in range(3):
    _L.group('me.w%d' % _k, _WEAP)
_L.group('en', _ENEMY, NEN)
_L.group('tm', _TEAM, NTM)
_L.group('bomb', _BOMB)
_L.group('wi', _ITEM, NITEM)
_L.add('wi.count', 1, 'number of visible world items / 8 (slots hold the nearest %d)' % NITEM)
_L.group('snd', _SOUND, NSND)
_L.add('snd.count', 1, 'number of heard sounds / 8 (slots hold the first %d)' % NSND)
SCHEMA = [(n, a, l, d) for n, a, l, d in _L.items]
OBS_DIM = _L.n
OFF = _L.off


def _spec_len(spec):
    return sum(n for _, n, _ in spec)


def schema_table():
    """markdown table of SCHEMA (repeated groups collapsed to their first entry)."""
    rows = ['| range | name | len | description |', '|---|---|---|---|']
    skip = set()
    for name, a, n, d in SCHEMA:
        pre = name.split('.')[0]
        if pre[-1].isdigit() and pre[:-1] in ('en', 'tm', 'wi', 'snd') and not pre.endswith('0'):
            continue
        if re.match(r'me\.w[12]\.', name):
            continue
        rows.append('| %d-%d | %s | %d | %s |' % (a, a + n - 1, name, n, d))
    return '\n'.join(rows)


# ---------------------------------------------------------------------------------------------- static map data
class ObsStatic:
    """Per-map constants: normalisation centre, zone landmarks, sites, map id."""

    def __init__(self, static, device='cuda'):
        m = static.get('map', static)
        self.id = m.get('id', '')
        self.map_idx = MAP_IDS.index(self.id) if self.id in MAP_IDS else -1
        b = m.get('bounds') or {}
        lo = list(b.get('min', [0.0, 0.0, 0.0])) + [0.0] * 3
        hi = list(b.get('max', [0.0, 0.0, 0.0])) + [0.0] * 3
        self.center = torch.tensor([(lo[i] + hi[i]) / 2 for i in range(3)], dtype=torch.float64, device=device)
        lm = m.get('route_landmarks') or {}
        if not lm:
            lm = {s['id']: s['center'] for s in m.get('sites') or []}
        self.zone_names = list(lm)[:NZ]
        self.zone_pos = torch.tensor([lm[k] for k in self.zone_names] or np.zeros((0, 3)), dtype=torch.float64,
                                     device=device).reshape(-1, 3)
        sites = m.get('sites') or []
        self.site_names = [s['id'] for s in sites][:NZ]
        self.site_pos = torch.tensor([s.get('center', [0, 0, 0]) for s in sites][:NZ] or np.zeros((0, 3)),
                                     dtype=torch.float64, device=device).reshape(-1, 3)
        self.device = device


# ---------------------------------------------------------------------------------------------- small helpers
def _f(x):
    return x.float().unsqueeze(-1)


def _oh(idx, n, mask=None):
    o = F.one_hot(idx.clamp(0, n - 1).long(), n).float()
    if mask is not None:
        o = o * mask.unsqueeze(-1).float()
    return o


def _view_frame(dx, dy, dz, yaw):
    c, sn = torch.cos(yaw), torch.sin(yaw)
    return dx * c - dy * sn, -dx * sn - dy * c, dz            # forward (cos y, -sin y), right (-sin y, -cos y)


def _rel(d3, yaw):
    f, r, u = _view_frame(d3[..., 0], d3[..., 1], d3[..., 2], yaw)
    return torch.stack([f, r, u], -1)


def _eye(crouch):
    """eye height above the feet in float64 (1.62 standing, 0.95 crouched)."""
    return torch.where(crouch, torch.tensor(EYE_CROUCH, dtype=torch.float64, device=crouch.device),
                       torch.tensor(EYE_STAND, dtype=torch.float64, device=crouch.device))


def _g(s, k, default=None):
    v = s.get(k)
    return default if v is None else v


def point_visible(s, mesh, pts, valid, smoke_fn=None, tick=None, backoff=0.03):
    """fpssim.obs.VisModel.point_visible for many points: pts [E,K,3] f64, valid [E,K] -> bool [E,10 observers,K].
    Point inside the 55/45 degree cone of an alive observer and the segment eye -> point (pulled back 3 cm) is not blocked
    by the static mesh (nor by smoke if smoke_fn(p0, p1, env, tick) is given)."""
    E, K = valid.shape
    dev = pts.device
    ex = s['x'][:, :, None]
    ey = s['y'][:, :, None]
    ez = (s['z'] + _eye(s['crouch']))[:, :, None]
    dx = pts[:, None, :, 0] - ex
    dy = pts[:, None, :, 1] - ey
    dz = pts[:, None, :, 2] - ez
    dh = torch.hypot(dx, dy)
    da = torch.atan2(-dy, dx) - s['yaw'][:, :, None]
    wrap = torch.atan2(torch.sin(da), torch.cos(da))
    in0 = (dh < 1e-9) & (dz.abs() < 1e-9)
    cone = in0 | ((wrap.abs() <= HALF_H) & ((torch.atan2(dz, dh) - s['pitch'][:, :, None]).abs() <= HALF_V))
    cand = cone & valid[:, None, :] & s['alive'][:, :, None]
    out = torch.zeros(E, 10, K, dtype=torch.bool, device=dev)
    if mesh is None:
        return cand
    idx = cand.nonzero(as_tuple=False)
    if len(idx) == 0:
        return out
    e, o, k = idx.unbind(1)
    d = torch.stack([dx[e, o, k], dy[e, o, k], dz[e, o, k]], -1)
    n = d.norm(dim=-1)
    n = torch.where(n == 0, torch.ones_like(n), n)
    p0 = torch.stack([ex[e, o, 0], ey[e, o, 0], ez[e, o, 0]], -1)
    p1 = pts[e, k] - backoff * d / n[:, None]
    clear = ~mesh.blocked(p0, p1)
    if smoke_fn is not None:
        t = tick if tick is not None else s['tick']
        clear &= ~smoke_fn(p0, p1, e, t)
    out[e, o, k] = clear
    return out


# ---------------------------------------------------------------------------------------------- audio (AudioEmitter + _audible)
# internal emitter types -> public kind and per-type constants (fpssim.obs.AudioEmitter, HEARD_BY_OTHERS / HEARD_BY_SELF)
_IT = ['foot_r', 'foot_l', 'jump', 'land_soft', 'land_hard', 'reload', 'bounce', 'planted', 'defused', 'exploded', 'beep', 'beep_fast',
       'fire_started', 'fire_ambient']
_IT_KIND = [0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
_IT_RADIUS = [25.0, 25.0, 16.0, 25.0, 30.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0, 24.0]    # -1 = no radius
_IT_DIRECT = [1, 0, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0]
_IT_HASPOS = [1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 1, 1, 1, 1]
_IT_OTHERS = [1, 0, 1, 1, 1, 0, 1, 1, 1, 1, 1, 1, 1, 1]     # kind in HEARD_BY_OTHERS and not local_only (the local footstep copy / reload are own-only)
_IT_SELF = [0, 1, 0, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0]       # kind in HEARD_BY_SELF and not remote_only
_IT_LOCAL = [0, 1, 0, 0, 0, 1] + [0] * 8                    # local_only flags (for the emitter-parity test)
_IT_REMOTE = [1] + [0] * 13
IT_FOOT_R, IT_FOOT_L, IT_JUMP, IT_LAND_SOFT, IT_LAND_HARD, IT_RELOAD, IT_BOUNCE, IT_PLANTED, IT_DEFUSED, IT_EXPLODED, IT_BEEP, \
    IT_BEEP_FAST, IT_FIRE_STARTED, IT_FIRE_AMBIENT = range(14)
FOOT_INTERVAL, RUN_SPEED, SOFT_LAND, HARD_LAND = 1.85, 2.5, -1.5, -5.2
NEAR, MID, CENTER_PAN = 8.0, 20.0, 0.20
NB = 8        # bounce / fire_started events per tick
NFIRE = 12    # active fires considered for fire_ambient


def _it_tab(device):
    return {k: torch.tensor(v, device=device) for k, v in dict(
        kind=_IT_KIND, radius=_IT_RADIUS, direct=_IT_DIRECT, haspos=_IT_HASPOS, others=_IT_OTHERS, self_=_IT_SELF).items()}


class GpuAudio:
    """Per-env emitter buffer: AudioEmitter of the CPU Arena, restricted to the emitters that can be heard.  Call `step` once per physics
    tick and `flush` at each decision.  Like the platform (Arena.step) only the emitters of the decision tick itself are delivered:
    `step` drops whatever the previous tick left in the buffer.
    events (all optional, tensors): reload [E,10] bool (reload_start of the seat); bounce [E,NB] bool + bounce_pos [E,NB,3];
    fire_started [E,NB] bool + fire_started_pos [E,NB,3] (one per grenade `detonate` event of kind molotov / incgrenade in this tick,
    i.e. the CPU appends one for the plain 'detonate', one for 'fire_started' / 'fire_failed' and one for 'fire_extinguished');
    plant_complete defuse_complete bomb_explode [E] bool; beep [E] int (0 none, 1 beep, 2 fast beep, at s['bomb_pos']; default: the Arena
    schedule (fpssim.arena.BEEP_SLOW / BEEP_FAST, offsets since plant_complete) from bomb_state / bomb_fuse_end / bomb_planted_tick when
    those keys are in `s`).  fire / draw / throw / plant_start / defuse_start events are accepted and ignored (never audible).
    `flush(fires=(pos [E,F,3], valid [E,F]))` appends one `fire_ambient` per active fire (GpuGrenades fi_pos / fi_valid), like Arena.step."""

    SNAP = ('x', 'y', 'z', 'vx', 'vy', 'vz', 'alive', 'crouch', 'grounded', 'step_distance')

    def __init__(self, E, device, cap=CAP):
        self.E, self.dev, self.cap = E, device, cap
        d = device
        self.n = torch.zeros(E, dtype=torch.long, device=d)
        self.itype = torch.zeros(E, cap, dtype=torch.int8, device=d)
        self.src = torch.full((E, cap), -1, dtype=torch.int8, device=d)
        self.pos = torch.zeros(E, cap, 3, dtype=torch.float64, device=d)
        self.last_step = torch.full((E, 10), float('nan'), dtype=torch.float64, device=d)
        self.acc = torch.zeros(E, 10, dtype=torch.float64, device=d)
        self.dropped = 0
        # candidate columns of one tick: (itype, src)
        cols = []
        for it in (IT_FOOT_R, IT_FOOT_L, IT_JUMP, IT_LAND_SOFT, IT_RELOAD):          # one column per seat (land: soft / hard chosen per event)
            cols += [(it, s_) for s_ in range(10)]
        cols += [(IT_BOUNCE, -1)] * NB
        cols += [(IT_PLANTED, -1), (IT_DEFUSED, -1), (IT_EXPLODED, -1), (IT_BEEP, -1)]
        cols += [(IT_FIRE_STARTED, -1)] * NB
        self._cols = cols
        self._col_it = torch.tensor([c[0] for c in cols], dtype=torch.int8, device=d)
        self._col_src = torch.tensor([c[1] for c in cols], dtype=torch.int8, device=d)
        self.NC = len(cols)
        self._beep_tab = self._load_beep_tab(d)

    @staticmethod
    def _load_beep_tab(device):
        """bomb beep schedule: ticks since plant_complete -> 0 none / 1 beep / 2 fast beep (fpssim.arena.BEEP_SLOW / BEEP_FAST)."""
        from fpssim.arena import BEEP_SLOW, BEEP_FAST
        tab = torch.zeros(2401, dtype=torch.long, device=device)
        tab[torch.tensor(sorted(BEEP_SLOW), device=device)] = 1
        tab[torch.tensor(sorted(BEEP_FAST), device=device)] = 2
        return tab

    def snapshot(self, s):
        return {k: s[k].clone() for k in self.SNAP if k in s}

    def clear(self, env_mask=None):
        if env_mask is None:
            self.n.zero_()
        else:
            self.n[env_mask] = 0

    def step(self, prev, s, events=None):
        ev = events or {}
        E, d = self.E, self.dev
        z = lambda *sh: torch.zeros(*sh, dtype=torch.bool, device=d)
        self.n = torch.zeros_like(self.n)                                  # only the decision tick's emitters are delivered
        alive = s['alive']
        sd = s['step_distance']
        walk = _g(s, 'walk_held', _g(s, 'act_walk', torch.zeros_like(alive))).bool()
        speed = torch.hypot(s['vx'], s['vy'])
        # cs2-web footstep rule per 60 Hz tick (fpssim.obs.AudioEmitter): accumulate the horizontal step distance while grounded, not
        # crouching / walking and 2.5 <= speed <= 12; emit at >= 1.85 and keep the remainder; reset on crouch / walk, speed < 1,
        # and on teleports / respawn (step_distance decreases or jumps by > 2.5 m in one tick)
        old = self.last_step
        last = torch.where(torch.isnan(old), sd, old)
        move = sd - last
        self.last_step = torch.where(alive, sd, old)
        quiet = s['crouch'] | walk
        reset1 = (move < 0) | (move > 2.5)
        run = ~reset1 & s['grounded'] & ~quiet & (speed >= RUN_SPEED) & (speed <= 12.0)
        reset3 = ~reset1 & ~run & (quiet | (speed < 1.0))
        acc = torch.where(reset1 | reset3, torch.zeros_like(self.acc), torch.where(run, self.acc + move, self.acc))
        emit = alive & run & (acc >= FOOT_INTERVAL)
        acc = torch.where(emit, torch.remainder(acc, FOOT_INTERVAL), acc)
        self.acc = torch.where(alive, acc, self.acc)
        pg, pvz = prev['grounded'], prev['vz']
        jump = alive & pg & ~s['grounded'] & (s['vz'] > 1.5)
        land = alive & ~pg & s['grounded'] & (pvz <= SOFT_LAND)
        hard = pvz <= HARD_LAND
        if 'beep' in ev:
            beep = ev['beep']
        elif 'bomb_planted_tick' in s and 'bomb_state' in s:
            off = s['tick'].long() - s['bomb_planted_tick'].long()
            on = (s['bomb_state'] == 2) & (s['bomb_fuse_end'] > 0) & (off >= 0) & (off <= 2400)
            beep = torch.where(on, self._beep_tab[off.clamp(0, 2400)], 0)
        else:
            beep = torch.zeros(E, dtype=torch.long, device=d)
        mask = torch.cat([emit, emit, jump, land, ev.get('reload', z(E, 10)),
                          ev['bounce'] if 'bounce' in ev else z(E, NB),
                          torch.stack([ev.get(k, z(E)) for k in ('plant_complete', 'defuse_complete', 'bomb_explode')], 1),
                          (beep > 0)[:, None],
                          ev['fire_started'] if 'fire_started' in ev else z(E, NB)], 1)
        P = torch.stack([s['x'], s['y'], s['z']], -1)                      # [E,10,3] emitter position = player feet
        zer = lambda n: torch.zeros(E, n, 3, dtype=torch.float64, device=d)
        bpos = ev.get('bounce_pos', zer(NB))
        fpos = ev.get('fire_started_pos', zer(NB))
        bp = s.get('bomb_pos', torch.zeros(E, 3, dtype=torch.float64, device=d))
        pos = torch.cat([P] * 5 + [bpos, zer(3), bp[:, None], fpos], 1)
        it = self._col_it[None, :].expand(E, -1).clone()
        it[:, 30:40] = torch.where(hard, IT_LAND_HARD, IT_LAND_SOFT).to(torch.int8)   # land columns: land_hard where vz <= HARD_LAND
        it[:, 3 * 10 + 10 + 10 + NB + 3] = torch.where(beep == 2, IT_BEEP_FAST, IT_BEEP).to(torch.int8)     # beep column
        self._insert(mask, it, self._col_src[None, :].expand(E, -1), pos)

    def _insert(self, mask, it, src, pos):
        csum = mask.long().cumsum(1)
        slot = self.n[:, None] + csum - 1
        ok = mask & (slot < self.cap)
        self.dropped += int((mask & ~ok).sum())
        e, c = ok.nonzero(as_tuple=True)
        k = slot[e, c]
        self.itype[e, k] = it[e, c]
        self.src[e, k] = src[e, c]
        self.pos[e, k] = pos[e, c]
        self.n = torch.clamp(self.n + mask.long().sum(1), max=self.cap)

    def flush(self, fires=None):
        """-> emitter table dict(valid [E,cap], itype, src, pos, n) and reset.  `fires = (pos [E,F,3] f64, valid [E,F] bool)` of the
        burning fires adds one fire_ambient emitter each (after the tick's emitters, like Arena.step)."""
        if fires is not None:
            fpos, fvalid = fires
            F_ = min(fpos.shape[1], NFIRE)
            E = self.E
            it = torch.full((E, F_), IT_FIRE_AMBIENT, dtype=torch.int8, device=self.dev)
            src = torch.full((E, F_), -1, dtype=torch.int8, device=self.dev)
            self._insert(fvalid[:, :F_].bool(), it, src, fpos[:, :F_])
        valid = torch.arange(self.cap, device=self.dev)[None, :] < self.n[:, None]
        out = dict(valid=valid, itype=self.itype.clone(), src=self.src.clone(), pos=self.pos.clone(), n=self.n.clone())
        self.n = torch.zeros_like(self.n)
        return out


def hear(s, em):
    """fpssim.obs._audible for every (listener, emitter): -> kind [E,10,NSND] long (-1 none), dir, band, count [E,10].
    Platform rules (fit on our own training.jsonl): own sounds -> self / self (footstep, landing, reload only); others only for the
    whitelisted kinds; no position -> unknown / unknown; beyond the radius -> not heard; no occlusion; distance from the listener's FEET
    (near < 8, mid < 20, else far); direction mirrored (source on the right -> 'left'), 'center' when |sin(azimuth)| < 0.2,
    non-directional kinds 'unknown'; emitters are never merged; dead listeners hear nothing."""
    dev = s['x'].device
    cap = em['itype'].shape[1]
    tab = _it_tab(dev)
    it = em['itype'].long()
    src = em['src'].long()[:, None, :]                                                    # [E,1,C]
    is_src = src == torch.arange(10, device=dev)[None, :, None]
    valid = em['valid'][:, None, :] & s['alive'][:, :, None]
    selfhear = valid & is_src & tab['self_'][it].bool()[:, None, :]
    haspos = tab['haspos'][it].bool()[:, None, :]
    oth = valid & ~is_src & tab['others'][it].bool()[:, None, :]
    nopos = oth & ~haspos
    pos = em['pos']
    dx = pos[:, None, :, 0] - s['x'][:, :, None]
    dy = pos[:, None, :, 1] - s['y'][:, :, None]
    dz = pos[:, None, :, 2] - s['z'][:, :, None]
    d = torch.sqrt(dx * dx + dy * dy + dz * dz)
    rad = tab['radius'][it][:, None, :]
    cand = oth & haspos & ((rad < 0) | (d <= rad))
    sn = torch.sin(torch.atan2(-dy, dx) - s['yaw'][:, :, None])
    direct = tab['direct'][it].bool()[:, None, :]
    dcode = torch.where(direct, torch.where(sn.abs() < CENTER_PAN, 4, torch.where(sn > 0, 2, 3)), 1)
    bcode = torch.where(d < NEAR, 2, torch.where(d < MID, 3, 4))
    aud = selfhear | nopos | cand
    dcode = torch.where(selfhear, 0, torch.where(nopos, 1, dcode))
    bcode = torch.where(selfhear, 0, torch.where(nopos, 1, bcode))
    ar = torch.arange(cap, device=dev)[None, None, :]
    key = torch.where(aud, ar, cap + ar)
    k = min(NSND, cap)
    sel = torch.topk(key, k, dim=-1, largest=False, sorted=True).indices                  # first audible emitters in emission order
    ok = torch.gather(aud, 2, sel)
    knd = torch.where(ok, tab['kind'][torch.gather(it[:, None, :].expand(-1, 10, -1), 2, sel)], -1)
    dd = torch.where(ok, torch.gather(dcode, 2, sel), 0)
    bb = torch.where(ok, torch.gather(bcode, 2, sel), 0)
    if k < NSND:
        pad = NSND - k
        knd = F.pad(knd, (0, pad), value=-1); dd = F.pad(dd, (0, pad)); bb = F.pad(bb, (0, pad))
    return knd, dd, bb, aud.sum(-1)


# ---------------------------------------------------------------------------------------------- the builder
def _cat(spec, pieces):
    assert len(spec) == len(pieces), (len(spec), len(pieces))
    for (name, n, _), p in zip(spec, pieces):
        assert p.shape[-1] == n, (name, n, tuple(p.shape))
    return torch.cat(pieces, -1)


def build_obs(s, vis_parts, st, mesh=None, audio=None, smoke_fn=None, out=None, ctx=None):
    """-> float32 [E,10,OBS_DIM].  s: state dict (module docstring), vis_parts bool [E,10 obs,10 tgt,3], st: ObsStatic,
    mesh: GpuMesh (bomb / world item point visibility; sounds have no occlusion), audio: GpuAudio.flush() table, smoke_fn(p0,p1,env,tick),
    out: optional preallocated float32 [E,10,OBS_DIM], ctx: optional scalars {'overtime_number': 0, 'win_target': 13} used when s lacks them."""
    dev = s['x'].device
    E = s['x'].shape[0]
    ctx = ctx or {}
    ar10 = torch.arange(10, device=dev)
    team = ar10 // 5
    sit = ar10 % 5
    tick = s['tick'].long()
    tl = tick[:, None]
    alive = s['alive']
    x, y, z = s['x'], s['y'], s['z']
    yaw, pitch = s['yaw'], s['pitch']
    P3 = torch.stack([x, y, z], -1)                                                       # [E,10,3] f64
    cen = st.center
    nades = _g(s, 'nades', torch.zeros(E, 10, NU, dtype=torch.int32, device=dev)).long()
    walk = _g(s, 'walk_held', _g(s, 'act_walk', torch.zeros_like(alive))).bool()
    active = s['active'].long()
    wid = s['w_wid'].long()                                                               # [E,10,3]
    # ---------------------------------------------------------------- public per-player block (what enemies reveal)
    act_wid = torch.gather(wid, 2, active[..., None]).squeeze(-1)                         # [E,10]
    mm = s['movement_mode'].long()
    pub = torch.cat([((P3 - cen) / POS).float(), _f(torch.sin(yaw)), _f(torch.cos(yaw)), _f(pitch / (math.pi / 2)),
                     _f(s['crouch']), _oh(act_wid, W, act_wid >= 0), _oh(mm, 4)], -1)    # [E,10,3+2+1+1+W+4]
    # ---------------------------------------------------------------- round block
    team_e = team[None, :].expand(E, -1)
    at = s['attack_team'].long()[:, None]
    side_att = team_e == at
    rw = s['round_wins'].long()
    own = team_e
    rw_own = torch.gather(rw[:, None, :].expand(-1, 10, -1), 2, own[..., None]).squeeze(-1)
    rw_en = torch.gather(rw[:, None, :].expand(-1, 10, -1), 2, (1 - own)[..., None]).squeeze(-1)
    al_t = torch.stack([alive[:, :5].sum(1), alive[:, 5:].sum(1)], 1)                      # [E,2]
    al_own = torch.gather(al_t[:, None, :].expand(-1, 10, -1), 2, own[..., None]).squeeze(-1)
    al_en = torch.gather(al_t[:, None, :].expand(-1, 10, -1), 2, (1 - own)[..., None]).squeeze(-1)
    ll = s['loss_level'].long()
    ll_own = torch.gather(ll[:, None, :].expand(-1, 10, -1), 2, own[..., None]).squeeze(-1)
    phase = s['phase'].long()
    rs_t = s['round_start_tick'].long()
    fuse_end = s['bomb_fuse_end'].long()
    bstate = s['bomb_state'].long()
    live_end = torch.where(fuse_end > 0, fuse_end, s['live_end'].long())
    pend = torch.where(phase == 0, rs_t + 360, torch.where(phase == 1, live_end, torch.where(phase == 2, s['post_end'].long(), tick)))
    prem = (pend - tick).clamp(min=0)
    ot = _g(s, 'overtime_number', torch.full((E,), int(ctx.get('overtime_number', 0)), dtype=torch.long, device=dev)).long()
    wt = _g(s, 'win_target', torch.full((E,), int(ctx.get('win_target', 13)), dtype=torch.long, device=dev)).long()
    b2 = lambda v: v[:, None].expand(-1, 10)
    rd = _cat(_ROUND, [
        _oh(torch.full((E, 10), max(st.map_idx, 0), device=dev), 5, torch.full((E, 10), st.map_idx >= 0, device=dev)),
        _f(b2(tick - _g(s, 't0', torch.zeros_like(tick)).long()) / TICK), _f(b2(s['round_index'].long().clamp(min=0)) / 24.0), _f(b2(tick - rs_t) / RTICK), _oh(b2(phase), 4),
        _f(b2(prem) / RTICK), _f(team_e), _oh(sit[None, :].expand(E, -1), 5), _f(side_att),
        torch.stack([rw_own / 13.0, rw_en / 13.0], -1).float(), torch.stack([al_own / 5.0, al_en / 5.0], -1).float(),
        _f(ll_own / 5.0), _f(b2(ot > 0)), _f(b2(ot) / 10.0), _f(b2(wt) / 13.0), _f(b2(rs_t + 1860 - tick) / 1860.0)])
    # ---------------------------------------------------------------- me block
    vf, vr, _ = _view_frame(s['vx'], s['vy'], s['vz'], yaw)
    rem = lambda a: ((a.long() - tl).clamp(min=0).float() / SEC)
    zero10 = torch.zeros(E, 10, dtype=torch.long, device=dev)
    ladder = s['ladder_id'].long()
    me = _cat(_ME, [
        ((P3 - cen) / POS).float(), torch.stack([torch.sin(yaw), torch.cos(yaw)], -1).float(), _f(pitch / (math.pi / 2)),
        torch.stack([s['vx'], s['vy'], s['vz']], -1).float() / VEL, torch.stack([vf, vr], -1).float() / VEL,
        _f(s['hp'].clamp(0, 100) / 100.0), _f(s['armor'].clamp(0, 100) / 100.0), _f(s['helmet']), _f(s['kit']),
        _f(s['cash'].double().clamp(0, CASH) / CASH), _f(alive), _f(s['crouch']), _f(s['grounded']), _f(walk),
        _f(_g(s, 'stand_blocked', _g(s, 'mv_stand_blocked', torch.zeros_like(alive)))), _oh(active, 3), _oh(s['zoom'].long(), 3), _oh(mm, 4),
        _f((ladder + 1).clamp(min=0) / 64.0), _f(rem(_g(s, 'reattach_until', _g(s, 'mv_reattach_until', zero10)))),
        _f(rem(_g(s, 'pickup_ready_tick', zero10))), _f(rem(s['switch_until'])),
        _f(rem(_g(s, 'throw_ready', zero10))), _f((_g(s, 'blind_until', zero10).long() - tl).clamp(min=0) / BLIND),
        nades.float() / 2.0, _f(s['has_bomb'])])
    # weapons [E,10,3,*]
    t3 = tick[:, None, None]
    sh = lambda k: s[k].long()
    present = wid >= 0
    rs = s['w_rs']
    sr = (sh('w_shot_ready') - t3).clamp(min=0).float() / SEC
    ru = sh('w_reload_until')
    reloading = ru >= 0
    rc = sh('w_reload_commit')
    shell = s['w_reload_shell']
    ls = sh('w_last_shot')
    has_last = ls >= 0
    since = (t3 - ls).clamp(min=0, max=SINCE_CLIP).float() / SINCE
    rl = lambda v, m: torch.where(m, (v - t3).clamp(min=0).float() / SEC, torch.zeros(1, device=dev))
    wp = _cat(_WEAP, [
        _f(present), _oh(wid, W, present), _f(sh('w_ammo') / AMMO), _f(sh('w_reserve') / RESERVE), _f(sr),
        _f(reloading), _f(rl(ru, reloading)), _f(rl(torch.where(shell, ru, rc), reloading & (shell | (rc >= 0)))),
        _f(s['w_reload_committed'] & reloading & ~shell), _f(shell & reloading), _f(sh('w_shots') / SHOTS), _f(has_last),
        _f(torch.where(has_last, since, torch.zeros(1, device=dev))), _f(rs[..., 0] / 64.0),
        (rs[..., 1:3] * ANG).float(), rs[..., 3:5].float(), (rs[..., 5:7] * ANG).float(), _f(s['w_inacc'] * INACC),
        _f(s['w_pressed'])])                                                                # [E,10,3,Fw]
    wp = wp * present[..., None].float()                                                # empty slots read as zeros
    # ---------------------------------------------------------------- visible enemies
    enemy = (team[:, None] != team[None, :])[None]
    anyp = vis_parts.any(-1)
    vis = anyp & enemy & alive[:, :, None] & alive[:, None, :]
    d3 = P3[:, None, :, :] - P3[:, :, None, :]                                            # [E,obs,tgt,3]
    dist = d3.norm(dim=-1)
    key = torch.where(vis, dist, torch.full_like(dist, float('inf')))
    idx = torch.sort(key, dim=-1, stable=True).indices[..., :NEN]                         # [E,10,5]
    ev = torch.gather(vis, 2, idx)
    ee = torch.arange(E, device=dev)[:, None, None]
    pg = pub[ee, idx]                                                                     # [E,10,5,Fp]
    d3g = torch.gather(d3, 2, idx[..., None].expand(-1, -1, -1, 3))                       # [E,10,5,3]
    relv = _rel(d3g, yaw[:, :, None])
    distg = torch.gather(dist, 2, idx)
    prt = torch.gather(vis_parts, 2, idx[..., None].expand(-1, -1, -1, 3)).float()
    evf = ev.float()[..., None]
                                                                                          # pub layout: pos3 yaw2 pitch1 crouch1 weapon(W) mode4
    en = _cat(_ENEMY, [evf, _oh(idx % 5, 5, ev), pg[..., 0:3] * evf, (relv / REL).float() * evf,
                       (distg / DIST).float()[..., None] * evf, pg[..., 3:5] * evf, pg[..., 5:6] * evf, pg[..., 6:7] * evf,
                       pg[..., 7:7 + W] * evf, pg[..., 7 + W:7 + W + 4] * evf, prt * evf]).reshape(E, 10, -1)
    # ---------------------------------------------------------------- teammates
    # zone of every player
    if len(st.zone_pos):
        dz_ = ((P3[:, :, None, :] - st.zone_pos[None, None]) ** 2).sum(-1)
        zone = dz_.argmin(-1)
        zoh = _oh(zone, NZ)
    else:
        zoh = torch.zeros(E, 10, NZ, device=dev)
    wmh = (F.one_hot(wid.clamp(min=0), W).float() * (present & (wid != KNIFE))[..., None].float()).sum(2)      # [E,10,W] multi-hot
    al = alive[..., None].float()
    tpl = torch.cat([_f(alive), _f(s['cash'].double().clamp(0, CASH) / CASH), zoh, wmh * al, nades.float() / 2.0 * al,
                     _f((s['armor'] > 0) & alive), _f(s['helmet'] & alive), _f(s['kit'] & alive)], -1)   # [E,10,*]
    own_idx = (team[:, None] * 5 + torch.arange(5, device=dev)[None, :])                  # [10,5] seats of own team
    tm_idx = torch.stack([own_idx[i][own_idx[i] != i] for i in range(10)])                # [10,4]
    tg = tpl[:, tm_idx]                                                                   # [E,10,4,F]
    tm_seat = _oh(tm_idx % 5, 5)[None].expand(E, -1, -1, -1)
    tm = torch.cat([tm_seat, tg], -1).reshape(E, 10, -1)
    # ---------------------------------------------------------------- bomb
    bpos = s['bomb_pos']
    carrier = s['bomb_carrier'].long()
    ctr = carrier.clamp(min=0)
    cvis = torch.gather(vis, 2, ctr[:, None, None].expand(-1, 10, 1)).squeeze(-1) & (carrier >= 0)[:, None]   # enemy carrier seen
    bvalid = (bstate >= 1)[:, None].expand(-1, 10)
    bvis = point_visible(s, mesh, bpos[:, None, :], bvalid[:, :1], smoke_fn, tick)[:, :, 0]
    known = side_att | torch.where((bstate == 0)[:, None], cvis, bvis & bvalid)
    hidden_state = torch.where(bstate >= 2, bstate, torch.full_like(bstate, 5))[:, None].expand(-1, 10)
    shown = torch.where(known, bstate[:, None].expand(-1, 10), hidden_state)
    fuse_valid = (fuse_end > 0)[:, None] & (known | (hidden_state != 5))
    carried = known & (carrier >= 0)[:, None]
    dbm = bpos[:, None, :] - P3
    rb = _rel(dbm, yaw)
    site = _g(s, 'bomb_site', None)
    if site is None:
        if len(st.site_pos):
            site = ((bpos[:, None, :2] - st.site_pos[None, :, :2]) ** 2).sum(-1).argmin(-1)
        else:
            site = torch.full((E,), -1, dtype=torch.long, device=dev)
        site = torch.where(bstate >= 2, site, torch.full_like(site, -1))
    site = site.long()
    site_oh = _oh(site[:, None].expand(-1, 10), NZ, known & (site >= 0)[:, None])
    obj = s['objective'].long()
    prog = s['obj_progress'].double()
    isp = (obj == 1) & (prog > 0)
    isd = obj == 2
    kf = known.float()[..., None]
    bomb = _cat(_BOMB, [
        _oh(shown, 6), kf, _f(fuse_valid), _f(fuse_valid.float() * (fuse_end[:, None] - tl).float() / FUSE),
        _oh(carrier[:, None].expand(-1, 10), 10, carried), _f(carried & (carrier[:, None] == ar10[None, :])),
        kf, ((bpos[:, None, :] - cen) / POS).float() * kf, (rb / REL).float() * kf,
        (dbm.norm(dim=-1) / DIST).float()[..., None] * kf, site_oh,
        _f(isp), _f(torch.where(isp, prog, torch.zeros_like(prog)) / PROG), _f(isd), _f(torch.where(isd, prog, torch.zeros_like(prog)) / PROG),
        _f(torch.where(isd, _g(s, 'bomb_duration', torch.zeros(E, dtype=torch.long, device=dev)).double()[:, None].expand(-1, 10), torch.zeros_like(prog)) / PROG)])
    # ---------------------------------------------------------------- world items
    if 'wi_valid' in s:
        wv, wk, wpos = s['wi_valid'].bool(), s['wi_kind'].long(), s['wi_pos']
        if wv.shape[1] < NITEM:
            pad = NITEM - wv.shape[1]
            wv = F.pad(wv, (0, pad)); wk = F.pad(wk, (0, pad)); wpos = F.pad(wpos, (0, 0, 0, pad))
        K = wv.shape[1]
        ivis = point_visible(s, mesh, wpos, wv, smoke_fn, tick) & alive[:, :, None]       # [E,10,K]
        dd = wpos[:, None, :, :] - P3[:, :, None, :]
        di = dd.norm(dim=-1)
        ikey = torch.where(ivis, di, torch.full_like(di, float('inf')))
        iord = torch.sort(ikey, dim=-1, stable=True).indices[..., :NITEM]
        iv = torch.gather(ivis, 2, iord)
        ivf = iv.float()[..., None]
        ddg = torch.gather(dd, 2, iord[..., None].expand(-1, -1, -1, 3))
        kg = wk[ee, iord]
        pgi = wpos[ee, iord]
        wi = torch.cat([_cat(_ITEM, [ivf, _oh(kg, W, iv), ((pgi - cen) / POS).float() * ivf,
                                     (_rel(ddg, yaw[:, :, None]) / REL).float() * ivf,
                                     (ddg.norm(dim=-1) / DIST).float()[..., None] * ivf]).reshape(E, 10, -1),
                        _f(ivis.sum(-1) / 8.0)], -1)
    else:
        wi = torch.zeros(E, 10, NITEM * _spec_len(_ITEM) + 1, device=dev)
    # ---------------------------------------------------------------- sounds
    if audio is not None:
        knd, dcode, bcode, cnt = hear(s, audio)
        sv = knd >= 0
        sf = sv.float()[..., None]
        snd = torch.cat([_cat(_SOUND, [sf, _oh(knd, NK, sv), _oh(dcode, 5, sv), _oh(bcode, 5, sv)]).reshape(E, 10, -1),
                         _f(cnt / 8.0)], -1)
    else:
        snd = torch.zeros(E, 10, NSND * _spec_len(_SOUND) + 1, device=dev)
    # ---------------------------------------------------------------- assemble
    o = torch.cat([rd, me, wp.reshape(E, 10, -1), en, tm, bomb, wi, snd], -1) if out is None else None
    if o is None:
        parts = [rd, me, wp.reshape(E, 10, -1), en, tm, bomb, wi, snd]
        a = 0
        for p in parts:
            out[..., a:a + p.shape[-1]] = p
            a += p.shape[-1]
        o = out
    assert o.shape[-1] == OBS_DIM, (o.shape, OBS_DIM)
    return o


# ---------------------------------------------------------------------------------------------- decode (debug / parity)
def decode_obs(obs, e, seat, st):
    """One env / seat vector -> nested dict with fpssim.obs.build_observation field names where they exist.
    Fields stored as remaining ticks decode to absolute ticks (value <= current tick means 'already elapsed');
    sentinel fields (reload_until, last_shot, ladder_id, fuse_end_tick) decode to None when unset."""
    v = obs[e, seat].detach().double().cpu().numpy()
    g = lambda name: v[OFF[name][0]:OFF[name][0] + OFF[name][1]]
    G = lambda name: float(g(name)[0])
    cen = st.center.cpu().numpy()
    tick = int(round(G('rd.match_tick') * TICK))
    team = int(round(G('rd.team')))
    side = 'attack' if G('rd.side_attack') > 0.5 else 'defend'
    ph = PHASES[int(np.argmax(g('rd.phase')))]
    rw = [int(round(x * 13)) for x in g('rd.round_wins')]
    al = [int(round(x * 5)) for x in g('rd.alive')]
    rw_t = rw if team == 0 else rw[::-1]
    al_t = al if team == 0 else al[::-1]
    ang = lambda sn, cs: float(math.atan2(sn, cs))
    pos = lambda name: (g(name) * POS + cen).tolist()
    me = {}
    me['x'], me['y'], me['z'] = pos('me.pos')
    me['yaw'] = ang(*g('me.yaw'))
    me['pitch'] = G('me.pitch') * math.pi / 2
    vel = g('me.vel') * VEL
    me['vx'], me['vy'], me['vz'] = vel.tolist()
    me['hp'] = G('me.hp') * 100; me['armor'] = G('me.armor') * 100
    me['helmet'] = G('me.helmet') > .5; me['has_kit'] = G('me.has_kit') > .5
    me['cash'] = G('me.cash') * CASH; me['alive'] = G('me.alive') > .5; me['crouch'] = G('me.crouch') > .5
    me['grounded'] = G('me.grounded') > .5; me['walk'] = G('me.walk') > .5; me['quiet'] = me['walk']
    me['stand_blocked'] = G('me.stand_blocked') > .5
    me['active_slot'] = int(np.argmax(g('me.active'))); me['zoom_level'] = int(np.argmax(g('me.zoom')))
    me['ads_progress'] = 1.0 if me['zoom_level'] > 0 else 0.0
    me['movement_mode'] = MODES[int(np.argmax(g('me.movement_mode')))]
    lid = int(round(G('me.ladder_id') * 64)) - 1
    me['ladder_id'] = None if lid < 0 else lid
    me['reattach_until'] = tick + int(round(G('me.reattach_rem') * SEC))
    me['pickup_ready_tick'] = tick + int(round(G('me.pickup_rem') * SEC))
    me['switch_until'] = tick + int(round(G('me.switch_rem') * SEC))
    me['throw_ready'] = tick + int(round(G('me.throw_rem') * SEC))
    me['blind_ticks'] = int(round(G('me.blind_rem') * BLIND))
    cnt = np.rint(g('me.throwables') * 2).astype(int)
    me['throwables'] = [UTIL_IDS[i] for i in range(NU) for _ in range(cnt[i])]
    gm = {'smokegrenade': 'smoke', 'hegrenade': 'frag', 'flashbang': 'flash'}
    me['throwable_kinds'] = [gm[k] for k in ('smokegrenade', 'hegrenade', 'flashbang') if k in me['throwables']]
    me['carrying_bomb'] = G('me.carrying_bomb') > .5
    ws = []
    for k in range(3):
        pre = 'me.w%d.' % k
        if G(pre + 'present') < .5:
            ws.append(None); continue
        gw = lambda n: g(pre + n)
        Gw = lambda n: float(gw(n)[0])
        w = dict(id=WEAPON_IDS[int(np.argmax(gw('id')))], ammo=Gw('ammo') * AMMO, reserve=Gw('reserve') * RESERVE,
                 shot_ready=tick + Gw('shot_ready') * SEC, shots=Gw('shots') * SHOTS)
        w['reload_until'] = tick + int(round(Gw('reload_rem') * SEC)) if Gw('reloading') > .5 else None
        w['last_shot'] = tick - int(round(Gw('since_shot') * SINCE)) if Gw('has_last_shot') > .5 else None
        pu = gw('punch') / ANG; pv = gw('punch_vel'); vp = gw('view_punch') / ANG
        w['recoil_pitch'], w['recoil_yaw'] = float(pu[0]), float(pu[1])
        w['aim_punch'] = dict(index=Gw('punch_index') * 64, pitch=float(pu[0]), yaw=float(pu[1]), velPitch=float(pv[0]),
                              velYaw=float(pv[1]), viewPitch=float(vp[0]), viewYaw=float(vp[1]))
        w['inaccuracy'] = Gw('inaccuracy') / INACC
        w['trigger_state'] = dict(pressed=Gw('pressed') > .5)
        if Gw('reloading') > .5:
            w['reload_state'] = dict(commit=tick + int(round(Gw('commit_rem') * SEC)), finish=w['reload_until'],
                                     committed=Gw('committed') > .5, shell=Gw('shell') > .5)
        else:
            w['reload_state'] = None
        w['last_update_tick'] = float(tick)
        ws.append(w)
    me['weapons'] = ws
    aw = ws[me['active_slot']] if me['active_slot'] < 3 else None
    me['ammo'] = int(round(aw['ammo'])) if aw else 0
    me['shot_ready'] = aw['shot_ready'] if aw else 0
    # visible enemies
    vis = []
    for k in range(NEN):
        pre = 'en%d.' % k
        if G(pre + 'valid') < .5:
            continue
        sd = (1 - team) * 5 + int(np.argmax(g(pre + 'seat')))
        wv = g(pre + 'weapon')
        parts = [n for n, f in zip(('head', 'chest', 'abdomen'), g(pre + 'parts')) if f > .5]
        x_, y_, z_ = pos(pre + 'pos')
        vis.append(dict(seat=sd, team=sd // 5, x=x_, y=y_, z=z_, yaw=ang(*g(pre + 'yaw')), pitch=G(pre + 'pitch') * math.pi / 2,
                        crouch=G(pre + 'crouch') > .5, weapon=WEAPON_IDS[int(np.argmax(wv))] if wv.max() > .5 else None,
                        movement_mode=MODES[int(np.argmax(g(pre + 'movement_mode')))], climb_velocity=0.0, lean=0.0, parts=parts))
    # teammates
    tms = []
    own = [s_ for s_ in range(team * 5, team * 5 + 5) if s_ != seat]
    for k in range(NTM):
        pre = 'tm%d.' % k
        sd = team * 5 + int(np.argmax(g(pre + 'seat')))
        zv = g(pre + 'zone')
        eq = [WEAPON_IDS[i] for i in np.where(g(pre + 'weapons') > .5)[0]]
        thr = np.rint(g(pre + 'throwables') * 2).astype(int)
        eq += [UTIL_IDS[i] for i in range(NU) for _ in range(thr[i])]
        if G(pre + 'armor') > .5: eq.append('armor')
        if G(pre + 'helmet') > .5: eq.append('helmet')
        if G(pre + 'kit') > .5: eq.append('defusekit')
        tms.append(dict(seat=sd, alive=G(pre + 'alive') > .5, cash=G(pre + 'cash') * CASH,
                        zone=st.zone_names[int(np.argmax(zv))] if zv.max() > .5 else '', equipment=eq))
    # bomb
    sidx = int(np.argmax(g('bomb.state')))
    b = dict(state=BOMB_STATES[sidx], fuse_end_tick=(tick + int(round(G('bomb.fuse_rem') * FUSE))) if G('bomb.fuse_valid') > .5 else None)
    if G('bomb.known') > .5:
        c = g('bomb.carrier')
        b['id'] = 'r%d:bomb' % int(round(G('rd.round_index') * 24))
        b['carrier'] = int(np.argmax(c)) if c.max() > .5 else None
        b['position'] = pos('bomb.pos')
        sv = g('bomb.site')
        b['site'] = st.site_names[int(np.argmax(sv))] if sv.max() > .5 else None
    if G('bomb.is_planter') > .5:
        b['plant_progress'] = G('bomb.plant_progress') * PROG
    if G('bomb.is_defuser') > .5:
        b['defuse_progress'] = G('bomb.defuse_progress') * PROG
        if G('bomb.defuse_duration') > 0:
            b['defuse_duration'] = G('bomb.defuse_duration') * PROG
    # world items
    items = []
    for k in range(NITEM):
        pre = 'wi%d.' % k
        if G(pre + 'valid') < .5:
            continue
        items.append(dict(kind=WEAPON_IDS[int(np.argmax(g(pre + 'kind')))], position=pos(pre + 'pos')))
    # sounds
    snds = []
    for k in range(NSND):
        pre = 'snd%d.' % k
        if G(pre + 'valid') < .5:
            continue
        snds.append(dict(type=SOUND_KINDS[int(np.argmax(g(pre + 'kind')))], direction=DIRS[int(np.argmax(g(pre + 'dir')))],
                         distance_band=BANDS[int(np.argmax(g(pre + 'band')))]))
    return dict(
        rules_version='rsi-fps-5.5', match_tick=tick, round_index=int(round(G('rd.round_index') * 24)),
        round_tick=int(round(G('rd.round_tick') * RTICK)), phase=ph, phase_remaining_ticks=int(round(G('rd.phase_remaining') * RTICK)),
        seat=seat, team=team, side=side, role=0, round_wins=rw_t, alive_by_team=al_t, me=me, teammates=tms, visible=vis,
        sounds=snds, heard=[], bomb=b, world_items=items, map_id=st.id, attack_team=team if side == 'attack' else 1 - team,
        period='overtime' if G('rd.overtime') > .5 else 'regulation', overtime_number=int(round(G('rd.overtime_number') * 10)),
        win_target=int(round(G('rd.win_target') * 13)), buy_deadline_tick=tick + int(round(G('rd.buy_remaining') * 1860)),
        loss_level=int(round(G('rd.loss_level') * 5)), n_visible_items=int(round(G('wi.count') * 8)),
        n_heard=int(round(G('snd.count') * 8)))
