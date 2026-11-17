"""Batched weapon state machine + recoil/inaccuracy for E matches x 10 players x 3 slots (port of fpssim/weapons.py + recoil.py).

State keys (SPEC): w_wid w_ammo w_reserve w_shots w_shot_ready w_reload_until w_reload_commit w_last_shot (long [E,10,3]),
w_reload_committed w_reload_shell w_pressed (bool [E,10,3]), w_inacc (f64 [E,10,3]), w_rs (f64 [E,10,3,7]),
active (long [E,10]), switch_until (long [E,10]), zoom (long [E,10]), last_knife (long [E,10]).
Order inside tick t (identical to WeaponSystem.tick): decay + reload progress -> switch -> zoom -> reload request -> fire.
"""
import math
import torch
from fpssim import recoil as R

DRAW_TICKS = 11
KNIFE_FIRST_GAP = 60
I_INDEX, I_PITCH, I_YAW, I_VP, I_VY, I_VWP, I_VWY = range(7)
NONE = -1


def new_state(E, device):
    z = lambda *s, dt=torch.long, v=0: torch.full((E, 10) + s, v, dtype=dt, device=device)
    return dict(w_wid=z(3, v=-1), w_ammo=z(3), w_reserve=z(3), w_shots=z(3), w_shot_ready=z(3), w_reload_until=z(3, v=-1),
                w_reload_commit=z(3, v=-1), w_last_shot=z(3, v=-1), w_reload_committed=z(3, dt=torch.bool),
                w_reload_shell=z(3, dt=torch.bool), w_pressed=z(3, dt=torch.bool), w_inacc=z(3, dt=torch.float64),
                w_rs=z(3, 7, dt=torch.float64), active=z(v=1), switch_until=z(), zoom=z(), last_knife=z(v=-10 ** 6))


def give(s, T, mask, slot, wid):
    """mask [E,10] bool: put a fresh weapon `wid` (long [E,10] or int) into `slot`."""
    wid = torch.as_tensor(wid, device=mask.device).expand(mask.shape)
    sl = (slice(None), slice(None), slot)
    for k, v in (('w_wid', wid), ('w_ammo', T['magazine'][wid.clamp(min=0)]), ('w_reserve', T['reserve'][wid.clamp(min=0)]),
                 ('w_shots', 0), ('w_shot_ready', 0), ('w_reload_until', -1), ('w_reload_commit', -1), ('w_last_shot', -1)):
        s[k][sl] = torch.where(mask, torch.as_tensor(v, device=mask.device, dtype=torch.long), s[k][sl])
    for k in ('w_reload_committed', 'w_reload_shell', 'w_pressed'):
        s[k][sl] &= ~mask
    s['w_inacc'][sl] = torch.where(mask, 0.0, s['w_inacc'][sl])
    s['w_rs'][sl] = torch.where(mask[..., None], 0.0, s['w_rs'][sl])


def _decay_step(rs, h):
    p, y = rs[..., I_PITCH], rs[..., I_YAW]
    f = math.exp(-R.DECAY2_EXP * h)
    p = p * f; y = y * f
    mag = torch.hypot(p, y); lin = R.DECAY2_LIN * h
    k = torch.where(mag > lin, 1 - lin / mag.clamp(min=1e-300), torch.zeros_like(mag))
    p = p * k; y = y * k
    vp, vy = rs[..., I_VP], rs[..., I_VY]
    p = p + vp * h * 0.5; y = y + vy * h * 0.5
    vf = math.exp(-R.VEL_DECAY * h)
    vp = vp * vf; vy = vy * vf
    p = p + vp * h * 0.5; y = y + vy * h * 0.5
    g = math.exp(-R.VIEW_PUNCH_DECAY * h)
    rs[..., I_PITCH] = p; rs[..., I_YAW] = y; rs[..., I_VP] = vp; rs[..., I_VY] = vy
    rs[..., I_VWP] *= g; rs[..., I_VWY] *= g


def _snap(rs):
    for a, b in ((I_VP, I_VY), (I_PITCH, I_YAW), (I_VWP, I_VWY)):
        m = (rs[..., a].abs() < 1e-6) & (rs[..., b].abs() < 1e-6)
        rs[..., a] = torch.where(m, 0.0, rs[..., a]); rs[..., b] = torch.where(m, 0.0, rs[..., b])


def _recovery(T, wid, crouch, in_air, index):
    w = wid.clamp(min=0)
    n = torch.floor(index)
    def remap(a, b, c, d):
        t = ((n - a) / (b - a).clamp(min=1e-9)).clamp(0, 1)
        return torch.where(a == b, d, c + (d - c) * t)
    ts, te = T['trans_start'][w].double(), T['trans_end'][w].double()
    rc = remap(ts, te, T['rec_crouch'][w], T['rec_crouch_final'][w])
    rsd = remap(ts, te, T['rec_stand'][w], T['rec_stand_final'][w])
    rt = torch.where(crouch, rc, rsd)
    rt = torch.where(in_air, T['rec_crouch'][w] * 4, rt)
    return torch.where(T['has_recoil'][w], rt, torch.full_like(rt, 0.3))


def _gather(x, idx):
    return x.gather(2, idx[..., None]).squeeze(2)


def _scatter(x, idx, v, mask):
    cur = _gather(x, idx)
    x.scatter_(2, idx[..., None], torch.where(mask, v, cur)[..., None])


def tick(s, T, t, alive, can_act, fire, fire2, reload, want_slot, zoom_req, crouch, in_air):
    """One tick for all players. Inputs [E,10]: alive/can_act/fire/fire2/reload/crouch/in_air bool; want_slot long (-1 none);
    zoom_req long (-1 = leave as is). t: int. Returns dict(shot, knife, knife_heavy, knife_first, ap_pitch, ap_yaw, pen, wid, ...)."""
    dev = alive.device
    wid3 = s['w_wid']; has = wid3 >= 0
    # ---------------- decay all slots (alive players only; dead players' weapons are not ticked in the CPU arena)
    rs = s['w_rs']
    live3 = (alive[..., None] & has)
    rs_new = rs.clone()
    _decay_step(rs_new, 1 / 64); _decay_step(rs_new, 1 / 60 - 1 / 64); _snap(rs_new)
    rs.copy_(torch.where(live3[..., None], rs_new, rs))
    rt = _recovery(T, wid3, crouch[..., None].expand_as(wid3), in_air[..., None].expand_as(wid3), rs[..., I_INDEX])
    pen = s['w_inacc'] * torch.exp(-(1 / 60) * math.log(10) / rt.clamp(min=0.01))
    pen = torch.where(pen < 1e-5, 0.0, pen)
    s['w_inacc'] = torch.where(live3 & (s['w_inacc'] > 0), pen, torch.where(live3, 0.0, s['w_inacc']))
    # ---------------- reload progress (active weapon)
    a = s['active']
    wid = _gather(wid3, a); w = wid.clamp(min=0)
    ru = _gather(s['w_reload_until'], a); rc = _gather(s['w_reload_commit'], a)
    rcm = _gather(s['w_reload_committed'], a); rsh = _gather(s['w_reload_shell'], a)
    ammo = _gather(s['w_ammo'], a); res = _gather(s['w_reserve'], a)
    mag = T['magazine'][w]
    rel = alive & (wid >= 0) & (ru >= 0)
    ev_commit = torch.zeros_like(alive); ev_finish = torch.zeros_like(alive)
    # shell: one insert per reload period (period >= 28 ticks -> at most one per tick)
    sh = rel & rsh & (t >= ru)
    ins = sh & (res > 0) & (ammo < mag)
    ammo = ammo + ins.long(); res = res - ins.long(); ev_commit |= ins
    cont = sh & (res > 0) & (ammo < mag)
    ru = torch.where(cont, ru + T['reload_ticks'][w], ru)
    fin_sh = sh & ~cont
    # magazine
    mg = rel & ~rsh
    do_commit = mg & ~rcm & (((rc >= 0) & (t >= rc)) | (t >= ru))
    take = torch.minimum(mag - ammo, res)
    ammo = torch.where(do_commit, ammo + take, ammo); res = torch.where(do_commit, res - take, res); rcm = rcm | do_commit
    ev_commit |= do_commit
    fin_mg = mg & (t >= ru)
    fin = fin_sh | fin_mg; ev_finish |= fin
    ru = torch.where(fin, -1, ru); rc = torch.where(fin_mg, -1, rc); rcm = rcm & ~fin; rsh = rsh & ~fin
    # ---------------- switch
    ws = want_slot
    tgt_has = (ws >= 0) & (_gather(has.long(), ws.clamp(0, 2)) > 0)
    sw = alive & can_act & tgt_has & (ws != a)
    cancel = sw & (ru >= 0)
    ru = torch.where(cancel, -1, ru); rc = torch.where(cancel, -1, rc); rcm = rcm & ~cancel; rsh = rsh & ~cancel
    # write back reload/ammo of the old active slot before switching
    for k, v in (('w_reload_until', ru), ('w_reload_commit', rc), ('w_reload_committed', rcm), ('w_reload_shell', rsh),
                 ('w_ammo', ammo), ('w_reserve', res)):
        _scatter(s[k], a, v, alive & (wid >= 0))
    newa = torch.where(sw, ws, a)
    _scatter(s['w_pressed'], newa, torch.zeros_like(sw), sw)
    s['active'] = newa; s['zoom'] = torch.where(sw, 0, s['zoom']); s['switch_until'] = torch.where(sw, t + DRAW_TICKS, s['switch_until'])
    a = newa
    wid = _gather(wid3, a); w = wid.clamp(min=0); valid = alive & (wid >= 0)
    ru = _gather(s['w_reload_until'], a); ammo = _gather(s['w_ammo'], a); res = _gather(s['w_reserve'], a); mag = T['magazine'][w]
    # ---------------- zoom
    zr = zoom_req
    zset = valid & (zr >= 0)
    zval = torch.where(ru >= 0, 0, torch.minimum(zr.clamp(min=0), T['n_zoom'][w]))
    s['zoom'] = torch.where(zset, zval, s['zoom'])
    # ---------------- reload request
    can_rel = valid & can_act & reload & (ru < 0) & (mag > 0) & (ammo < mag) & (res > 0) & (t >= s['switch_until'])
    s['zoom'] = torch.where(can_rel, 0, s['zoom'])
    shell = T['shell'][w]
    ru = torch.where(can_rel, t + T['reload_ticks'][w], ru)
    commit_t = torch.where(ammo == 0, T['commit_empty'][w], T['commit_full'][w])
    _scatter(s['w_reload_until'], a, ru, can_rel)
    _scatter(s['w_reload_commit'], a, torch.where(shell, -1, t + commit_t), can_rel)
    _scatter(s['w_reload_committed'], a, torch.zeros_like(can_rel), can_rel)
    _scatter(s['w_reload_shell'], a, shell, can_rel)
    rsh = _gather(s['w_reload_shell'], a)
    # ---------------- fire
    knife = wid == T['knife_id'] if 'knife_id' in T else torch.zeros_like(valid)
    trig = fire | (knife & fire2)
    pressed = _gather(s['w_pressed'], a)
    edge = trig & ~pressed
    _scatter(s['w_pressed'], a, trig, valid)
    sr = _gather(s['w_shot_ready'], a)
    base = valid & can_act & trig & (t >= sr) & (t >= s['switch_until'])
    gun_ok = (~((ru >= 0) & ~(rsh & (ammo > 0)))) & (ammo > 0) & (T['automatic'][w] | edge)
    shot = base & ~knife & gun_ok
    kn = base & knife
    heavy = kn & fire2
    first = kn & ((t - s['last_knife']) > KNIFE_FIRST_GAP)
    s['last_knife'] = torch.where(kn, t, s['last_knife'])
    _scatter(s['w_shot_ready'], a, t + torch.where(heavy, 60, 30), kn)
    # gun shot
    _scatter(s['w_reload_until'], a, torch.full_like(ru, -1), shot & (ru >= 0))
    _scatter(s['w_reload_shell'], a, torch.zeros_like(shot), shot & (ru >= 0))
    _scatter(s['w_reload_commit'], a, torch.full_like(ru, -1), shot & (ru >= 0))
    _scatter(s['w_ammo'], a, ammo - 1, shot)
    _scatter(s['w_shots'], a, _gather(s['w_shots'], a) + 1, shot)
    _scatter(s['w_last_shot'], a, torch.full_like(ru, t), shot)
    _scatter(s['w_shot_ready'], a, t + T['fire_ticks'][w], shot)
    rsa = rs.gather(2, a[..., None, None].expand(-1, -1, 1, 7)).squeeze(2)          # [E,10,7]
    pena = _gather(s['w_inacc'], a)
    ap_pitch, ap_yaw = rsa[..., I_PITCH].clone(), rsa[..., I_YAW].clone()
    # kick
    idx = (torch.floor(rsa[..., I_INDEX]).long() % 64)
    ent = T['recoil_table'][w, idx]                                                 # [E,10,2]
    c, sn, m = torch.cos(ent[..., 0]), torch.sin(ent[..., 0]), ent[..., 1]
    kick = shot & T['has_recoil'][w]
    rsa2 = rsa.clone()
    rsa2[..., I_VP] += c * m; rsa2[..., I_VY] -= sn * m
    rsa2[..., I_VWP] += c * m * R.VIEW_PUNCH_EXTRA; rsa2[..., I_VWY] -= sn * m * R.VIEW_PUNCH_EXTRA
    rsa2[..., I_INDEX] += 1
    rsa = torch.where(kick[..., None], rsa2, rsa)
    rs.scatter_(2, a[..., None, None].expand(-1, -1, 1, 7), rsa[:, :, None, :])
    _scatter(s['w_inacc'], a, pena + T['inacc_fire'][w], shot)
    s['zoom'] = torch.where(shot & T['unzoom_after_shot'][w], 0, s['zoom'])
    return dict(shot=shot, knife=kn, knife_heavy=heavy, knife_first=first, ap_pitch=ap_pitch, ap_yaw=ap_yaw, pen=pena,
                wid=wid, ev_commit=ev_commit, ev_finish=ev_finish, ev_reload_start=can_rel, ev_draw=sw)
