"""MeshMover on triangulated whitebox maps (borgo / molo / nevaio) vs the analytic whitebox Mover, same teacher forcing.

usage: python tools/meshmove_wb_validate.py --model mesh|old <rec>... [validate.movement_mesh options]
Geometry = grenades.BoxContact's whitebox model: float32 boxes, ramps cut into their stair steps (bottom at ground-0.002),
ground plane at ground.z-0.002 (two big triangles covering bounds+20 m).  Triangulated into cs2-web raw coordinates
(y up) with the Dust2-style basis [[0,0,-1],[1,0,0],[0,1,0]], offset 0, so world = (-rz, rx, ry) and yaw conventions
are identical to Dust2.  Box faces wound outward ((c-b)x(a-b) points out of the box).
--model old runs movement.Mover + collision.BoxWorld through the identical block selection / input search / scenario code.
"""
import os, sys, types, hashlib
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from fpssim import meshmove as MM
from fpssim.movement import Mover
from fpssim.collision import BoxWorld
import validate.movement_mesh as V

BASIS = [[0, 0, -1], [1, 0, 0], [0, 1, 0]]
OFFSET = [0.0, 0.0, 0.0]


def wb_boxes(m):
    f32 = lambda v: float(np.float32(v))
    rows = []
    for b in m.get('boxes', []):
        rows.append((f32(b['x'] - b['w'] / 2), f32(b['y'] - b['d'] / 2), f32(b['z']),
                     f32(b['x'] + b['w'] / 2), f32(b['y'] + b['d'] / 2), f32(b['z'] + b['h'])))
    stairs = {s['ramp_id']: s for s in m.get('stairs', [])}
    gz = float((m.get('ground') or {}).get('z', 0.0))
    for r in m.get('ramps', []):
        st = stairs.get(r['id']); n = st['steps'] if st else 1
        ax = r['axis']
        lo, ln = (r['x'] - r['w'] / 2, r['w']) if ax == 'x' else (r['y'] - r['d'] / 2, r['d'])
        for i in range(n):
            top = r['z0'] + (i + 0.5) * (r['z1'] - r['z0']) / n
            a0, a1 = lo + ln * i / n, lo + ln * (i + 1) / n
            row = (a0, r['y'] - r['d'] / 2, gz - 0.002, a1, r['y'] + r['d'] / 2, top) if ax == 'x' else \
                  (r['x'] - r['w'] / 2, a0, gz - 0.002, r['x'] + r['w'] / 2, a1, top)
            rows.append(tuple(f32(v) for v in row))
    return np.array(rows, float).reshape(-1, 6), f32(gz - 0.002)


def to_raw(p):                       # world (x,y,z) -> raw (wy, wz, -wx)
    p = np.asarray(p, float)
    return np.stack([p[..., 1], p[..., 2], -p[..., 0]], -1)


def _quad(c, center):
    """two triangles for quad corners c[4] (raw, in order around the face), wound so that the normal points away from center."""
    out = []
    for t in ((c[0], c[1], c[2]), (c[0], c[2], c[3])):
        a, b, cc = t
        n = np.cross(cc - b, a - b)
        if np.dot(n, (a + b + cc) / 3 - center) < 0: t = (a, cc, b)
        out.append(t)
    return out


def triangulate(m):
    B, g = wb_boxes(m)
    tris = []
    for x0, y0, z0, x1, y1, z1 in B:
        P = lambda x, y, z: to_raw((x, y, z))
        cen = to_raw(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
        faces = [[P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)],    # top
                 [P(x0, y0, z0), P(x1, y0, z0), P(x1, y1, z0), P(x0, y1, z0)],    # bottom
                 [P(x0, y0, z0), P(x1, y0, z0), P(x1, y0, z1), P(x0, y0, z1)],
                 [P(x0, y1, z0), P(x1, y1, z0), P(x1, y1, z1), P(x0, y1, z1)],
                 [P(x0, y0, z0), P(x0, y1, z0), P(x0, y1, z1), P(x0, y0, z1)],
                 [P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, z1), P(x1, y0, z1)]]
        for f in faces: tris += _quad(f, cen)
    bd = m.get('bounds') or {'min': [-200, -200], 'max': [200, 200]}
    gx0, gy0 = bd['min'][0] - 20, bd['min'][1] - 20; gx1, gy1 = bd['max'][0] + 20, bd['max'][1] + 20
    f = [to_raw((gx0, gy0, g)), to_raw((gx1, gy0, g)), to_raw((gx1, gy1, g)), to_raw((gx0, gy1, g))]
    tris += _quad(f, to_raw(((gx0 + gx1) / 2, (gy0 + gy1) / 2, g - 1.0)))
    return np.array(tris, np.float32)


def make_wb_world(m, cache_dir, **kw):
    T = triangulate(m)
    os.makedirs(cache_dir, exist_ok=True)
    h = hashlib.sha256(T.tobytes()).hexdigest()[:12]
    path = os.path.join(cache_dir, f'wb_{m["id"]}_{h}.f32')
    if not os.path.exists(path):
        tmp = f'{path}.{os.getpid()}'; T.tofile(tmp); os.replace(tmp, path)     # atomic: parallel runs share the cache
    return MM.MeshWorld(path, BASIS, OFFSET, ladders=m.get('ladders', []), vertical=m.get('vertical_rules'),
                        cache_dir=cache_dir, **{k: v for k, v in kw.items() if k in ('leaf_size', 'order_mode')})


class OldMover(Mover):
    """analytic whitebox Mover behind the MeshMover hooks used by validate.movement_mesh (world argument ignored)."""
    def __init__(self, **kw):
        super().__init__()
        self.fixed_local = None
        self.crouch_factor = self.p.crouch_factor; self.walk_factor = self.p.walk_factor
        self.crouch_walk_factor = self.p.crouch_walk_factor; self.air_accel_base = 'wish'
        self.bw = OldMover.box_world

    def local_for_block(self, world, s, **kw): return None

    def step(self, s, a, M, world, others=(), tick=0, objective_locked=False):
        return super().step(s, a, M, self.bw, others, tick, objective_locked)


if __name__ == '__main__':
    model = 'mesh'
    if '--model' in sys.argv:
        k = sys.argv.index('--model'); model = sys.argv[k + 1]; del sys.argv[k:k + 2]
    cache = os.environ.get('FPS_MESH_CACHE', './fps_data/tmp/meshcache')
    ns = types.SimpleNamespace(**{k: getattr(MM, k) for k in dir(MM) if not k.startswith('__')})

    _real = MM.make_mesh_world

    def mk(m, assets, cache_dir=None, **kw):
        if not m.get('boxes'):                       # Dust2/Mirage: the real platform mesh (same patched search)
            return _real(m, assets, cache_dir=cache, **kw)
        OldMover.box_world = BoxWorld(m)
        return make_wb_world(m, cache, **kw)
    ns.make_mesh_world = mk
    _infer = V.infer

    def infer_both(mv, world, s0, tgt, base, M, others, gseq):
        """validate.movement_mesh seeds its input search with a free-motion model whose ground/air sequence comes from the
        start state; for landing blocks (air -> ground in the first substeps) that seed is all-air and the 80-eval compass
        search cannot walk to the right input (landing errors of ~25 mm / 1 m/s were this artefact).  Seed with both."""
        r1 = _infer(mv, world, s0, tgt, base, M, others, gseq)
        if all(gseq): return r1
        r2 = _infer(mv, world, s0, tgt, base, M, others, [True] * 3)
        return r1 if r1[0][0] <= r2[0][0] else (r2[0], r1[1] + r2[1])
    V.infer = infer_both
    if model == 'old': ns.MeshMover = OldMover
    V.MM = ns
    V.main()
