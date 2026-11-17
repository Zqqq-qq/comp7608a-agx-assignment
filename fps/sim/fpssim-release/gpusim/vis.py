"""Batched enemy visibility (port of fpssim.visibility.visible_enemies; validated 0.99997-0.999999 per pair on recordings).

Rule: observer alive and not blind (blind_start <= t < blind_until); target alive enemy; |horizontal angle to the target's feet|
<= 55 deg; per body point (head h-0.16, chest (upper_lo + h-0.18)/2, abdomen 0.3h; h = 1.8 / 1.1 crouched, upper_lo = 0.75 / 0.45):
|elevation(eye -> point) - pitch| <= 45 deg, static line of sight clear (float64 any-hit segment test, same as TriMesh.intersect), and
not blocked by smoke (`smoke_fn`, e.g. GpuGrenades.smoke_blocks).  Eye = feet + 1.62 (0.95 crouched).

    from gpusim.vis import visible, whitebox_mesh
    parts = visible(state, mesh, tick, smoke_fn=None)      # bool [E,10 obs,10 tgt,3 (head, chest, abdomen)]
    seen  = parts.any(-1)                                   # bool [E,10,10]

`mesh`: gpusim.ray.GpuMesh of the exact Dust2 mesh, or of the triangulated whitebox (`whitebox_mesh(static, device)`: float32 boxes,
stair-stepped ramps, ground plane at -0.002; the same geometry as fpssim.grenades.BoxContact).
`smoke_fn(p0[R,3], p1[R,3], env_idx[R], tick) -> bool[R]`.  `tick`: int, or a [E] tensor (per match clock).
"""
import math
import torch

HALF_H = math.radians(55.0)
HALF_V = math.radians(45.0)
_C = {}


def _consts(dev):
    c = _C.get(dev)
    if c is None:
        f = lambda v: torch.tensor(v, dtype=torch.float64, device=dev)
        c = _C[dev] = dict(eye=(f(0.95), f(1.62)), h=(f(1.1), f(1.8)), ulo=(f(0.45), f(0.75)), c016=f(0.16), c018=f(0.18), c03=f(0.3),
                           team=torch.arange(10, device=dev) // 5, seat=torch.arange(10, device=dev))
    return c


def whitebox_mesh(static, device='cuda'):
    """GpuMesh of a whitebox map: tools.meshmove_wb_validate.triangulate (= BoxContact geometry) in world coordinates."""
    import numpy as np
    from tools.meshmove_wb_validate import triangulate, BASIS
    from .ray import GpuMesh
    raw = triangulate(static).astype(np.float64)                  # cs2-web raw coordinates (y up), float32 values
    tri = np.einsum('ij,tkj->tki', np.asarray(BASIS, np.float64), raw)
    return GpuMesh(tri, device)


def candidates(s, t, teammates=False):
    """prefilter (alive / blind / team / horizontal cone / vertical cone per point).  Returns (cand bool [E,10,10,3], geometry tensors)."""
    dev = s['x'].device; k = _consts(dev)
    cr = s['crouch']
    ez = s['z'] + torch.where(cr, k['eye'][0], k['eye'][1])
    h = torch.where(cr, k['h'][0], k['h'][1]); ulo = torch.where(cr, k['ulo'][0], k['ulo'][1])
    hz = torch.stack([h - k['c016'], (ulo + h - k['c018']) / 2, k['c03'] * h], -1)           # [E,10,3] per target
    dx = s['x'][:, None, :] - s['x'][:, :, None]; dy = s['y'][:, None, :] - s['y'][:, :, None]   # [E,obs,tgt] (target - observer)
    az = torch.atan2(-dy, dx)
    da = az - s['yaw'][:, :, None]
    hok = torch.atan2(torch.sin(da), torch.cos(da)).abs() <= HALF_H
    team = k['team']
    enemy = team[None, :, None] != team[None, None, :]
    if teammates:
        enemy = k['seat'][None, :, None] != k['seat'][None, None, :]
    if torch.is_tensor(t) and t.dim() == 1:
        t = t[:, None]
    obs_ok = s['alive'] & ~((s['blind_start'] <= t) & (t < s['blind_until']))
    pair = obs_ok[:, :, None] & s['alive'][:, None, :] & enemy & hok                        # [E,10,10]
    tz = s['z'][:, None, :, None] + hz[:, None, :, :]                                      # [E,1->obs,tgt,3]
    dxy = torch.hypot(dx, dy)[..., None]
    el = torch.atan2(tz - ez[:, :, None, None], dxy) - s['pitch'][:, :, None, None]
    cand = pair[..., None] & (el.abs() <= HALF_V)                                            # [E,10,10,3]
    return cand, ez, hz


def visible(s, mesh, t, smoke_fn=None, teammates=False):
    """s: state dict with x,y,z,yaw,pitch [E,10] f64; crouch, alive [E,10] bool; blind_start, blind_until [E,10] int.
    Returns parts bool [E,10(obs),10(tgt),3(head,chest,abdomen)]."""
    E = s['x'].shape[0]; dev = s['x'].device
    cand, ez, hz = candidates(s, t, teammates)
    idx = cand.nonzero(as_tuple=False)
    out = torch.zeros(E, 10, 10, 3, dtype=torch.bool, device=dev)
    if len(idx) == 0:
        return out
    e, o, g, k = idx.unbind(1)
    p0 = torch.stack([s['x'][e, o], s['y'][e, o], ez[e, o]], -1)
    p1 = torch.stack([s['x'][e, g], s['y'][e, g], (s['z'][e, g] + hz[e, g, k])], -1)
    clear = ~mesh.blocked(p0, p1)
    if smoke_fn is not None:
        clear &= ~smoke_fn(p0, p1, e, t)
    out[e, o, g, k] = clear
    return out
