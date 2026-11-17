"""Wet-gated BC policy v4.

Wet + low-speed/lap0 uses the start throttle head; otherwise the general
throttle head. Brake/steer are per-action ridge v2. Dry actions are returned
bit-identically.
"""
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_V2 = os.path.join(ROOT, "training", "bc_model_v2.npz")
THROTTLE = os.path.join(ROOT, "training", "throttle_mlp2.npz")
START = os.path.join(ROOT, "training", "throttle_start_mlp.npz")


def _expand(x):
    core = x[:, [0, 4, 5]]
    extra = np.stack([core[:, 0] ** 2, core[:, 1] ** 2, core[:, 2] ** 2,
                      core[:, 0] * core[:, 1], core[:, 0] * core[:, 2],
                      core[:, 1] * core[:, 2]], axis=1)
    return np.concatenate([x, extra], axis=1)


class BCPolicy:
    def __init__(self):
        d = np.load(MODEL_V2)
        self.m = {k: (d[f"mask{k}"], d[f"mean{k}"], d[f"std{k}"], d[f"w{k}"]) for k in range(3)}
        t = np.load(THROTTLE)
        self.t_mask = t["mask"].astype(np.int64); self.t_mean = t["mean"].astype(np.float64)
        self.t_std = t["std"].astype(np.float64); self.W1 = t["W1"].astype(np.float64)
        self.b1 = t["b1"].astype(np.float64); self.W2 = t["W2"].astype(np.float64); self.b2 = t["b2"].astype(np.float64)
        s = np.load(START)
        self.s_mask = s["mask"].astype(np.int64); self.s_mean = s["mean"].astype(np.float64)
        self.s_std = s["std"].astype(np.float64); self.S1 = s["W1"].astype(np.float64)
        self.Sb1 = s["b1"].astype(np.float64); self.S2 = s["W2"].astype(np.float64); self.Sb2 = s["b2"].astype(np.float64)
        lp = os.path.join(ROOT, "training", "data", "parkland_line.npz")
        if os.path.exists(lp):
            ld = np.load(lp); self.line_s = ld["s"]; self.line_n = ld["n"]
        else:
            self.line_s = np.array([0]); self.line_n = np.array([0.0])

    def _ridge(self, k, raw):
        mask, mean, std, w = self.m[k]
        x = _expand(np.asarray(raw, dtype=np.float64).reshape(1, -1)[:, mask])
        x = (x - mean) / std
        xb = np.concatenate([x, np.ones((len(x), 1))], axis=1)
        return float((xb @ w)[0])

    def _head(self, raw, start):
        if start:
            mask, mean, std, W1, b1, W2, b2 = (self.s_mask, self.s_mean, self.s_std, self.S1, self.Sb1, self.S2, self.Sb2)
        else:
            mask, mean, std, W1, b1, W2, b2 = (self.t_mask, self.t_mean, self.t_std, self.W1, self.b1, self.W2, self.b2)
        x = _expand(np.asarray(raw, dtype=np.float64).reshape(1, -1)[:, mask])
        x = (x - mean) / std
        h = np.tanh(x @ W1 + b1)
        return float(1.0 / (1.0 + np.exp(-(h @ W2 + b2)[0, 0])))

    def _start_throttle(self, speed, gap_ahead, fallback_throttle=0.0):
        """Four-class start rule; never deadlock at standstill.

        At speed<1 use fallback (official) launch throttle, at least 0.6.
        Above that: clear ->1.0, partial gap ->0.7, blocked ->0.15.
        """
        if speed < 1.0:
            return max(0.6, float(fallback_throttle))
        if gap_ahead is None:
            return 1.0
        if gap_ahead > 4.0:
            return 1.0
        if gap_ahead > 1.0:
            return 0.7
        return 0.15

    def predict(self, features, start=False, gap_ahead=None, fallback_throttle=0.0):
        raw = np.asarray(features, dtype=np.float64).reshape(-1)
        throttle = (self._start_throttle(float(raw[0]), gap_ahead, fallback_throttle)
                    if start else self._head(raw, False))
        return np.array([
            np.clip(throttle, 0.0, 1.0),
            np.clip(self._ridge(1, raw), 0.0, 1.0),
            np.clip(self._ridge(2, raw), -1.0, 1.0),
        ])

    def apply(self, features, fallback_action, wet, gap_ahead=None, track_id=None,
              parkland_guard=False, steer_source="bc"):
        action = dict(fallback_action)
        if float(wet) < 0.3:
            return action
        raw = np.asarray(features, dtype=np.float64).reshape(-1)
        # FEATURES: 0 speed, 4 n, 5 s_norm, 25 lap.
        s_norm = float(raw[5])
        on_start = s_norm > 0.88 or s_norm < 0.06
        start = float(raw[0]) < 30.0 and float(raw[25]) <= 0.5 and on_start
        p = self.predict(raw, start=start, gap_ahead=gap_ahead,
                         fallback_throttle=float(fallback_action.get("throttle", 0.0)))
        action["throttle"] = float(p[0])
        action["brake"] = 0.0 if (start and float(raw[0]) < 1.0) else float(p[1])
        if steer_source == "bc":
            action["steer"] = float(p[2])
        # steer_source == "v8": keep the v8 fallback steer (bounded hybrid)
        if track_id == "parkland" and parkland_guard:
            n = float(raw[4])
            s_abs = float(raw[5]) * 5795.843
            k = int(s_abs // 2)
            target = float(self.line_n[k]) if 0 <= k < len(self.line_n) else 0.0
            err = n - target
            if abs(err) > 0.25:
                action["steer"] = max(-0.9, min(0.9, action["steer"] - 0.8 * err))
            if abs(n) > 5.5:
                action["brake"] = max(action["brake"], 0.5)
                action["throttle"] = min(action["throttle"], 0.0)
        return action




