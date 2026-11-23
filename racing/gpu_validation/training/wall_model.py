"""CPU wall/damage wrapper for the reference model.

Crossover uses the per-2m limits learned from 240 real damage retirements
(0.8 m extra clearance). Other tracks use a conservative 5.6 m fallback.
This is a safety proxy, not the platform collision engine.
"""
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.environ.get("GPUSIM_REF", r"C:\Users\25934\AppData\Local\Temp\agx_racing_gpusim\agx_racing_gpusim\sim\ref"))
import model as MD  # noqa: E402


class WallDamageModel:
    def __init__(self, track_id, fallback=5.6):
        self.track_id = str(track_id)
        self.fallback = float(fallback)
        self.retired = False
        self.damage = False
        self.hit_s = None
        self.hit_n = None
        self._limits = None
        if self.track_id == "crossover":
            p = os.path.join(ROOT, "candidate_patch_v8", "crossover_limits.npz")
            if os.path.exists(p):
                d = np.load(p)
                self._limits = (d["s"], d["left"], d["right"])

    def _bounds(self, s, track=None, st=None):
        if self._limits is not None:
            k = int(float(s) // 2)
            if 0 <= k < len(self._limits[0]):
                return float(self._limits[1][k]), float(self._limits[2][k])
        if track is not None and st is not None:
            return float(track.wl[st.i_trk]) - 0.1, -float(track.wr[st.i_trk]) + 0.1
        return self.fallback, -self.fallback

    def observe(self, st, track=None):
        """Return (left,right) and mark damage if outside."""
        left, right = self._bounds(st.s, track, st)
        if float(st.n) > left or float(st.n) < right:
            self.retired = True
            self.damage = True
            self.hit_s, self.hit_n = float(st.s), float(st.n)
        return left, right

    def step(self, car, track, st, action, env):
        MD.tick(car, track, st, action, env)
        self.observe(st, track)
        if self.retired:
            st.vx = st.vy = 0.0
        return self.retired




