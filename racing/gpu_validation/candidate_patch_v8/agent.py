"""Candidate wrapper: official starter + three targeted race fixes.

1. highland start-line -0.2 steer bias (validated on the 3 qualifying logs).
2. crossover |n|<=2.5 s5250-5700 gain0.8 + brake>4 + highland n>3.0 (v8; v6 fast setup
   retirements were wall damage at s~5421, n~4.55; not off-track/contact).
3. dry two-compound pit fallback (pit_strategy.py).

The base driver is the archived official starter (base_agent.py); this wrapper
only adjusts the returned legal 9-field action. No engine imports.
"""
import math
import os
from pathlib import Path

import numpy as np

import base_agent as _base
from pit_strategy import DryCompoundPit
from start_assist import HighlandStartAssist

TRACK_LENGTHS = {
    "parkland": 5795.843091436305,
    "highland": 6999.367280545016,
    "crossover": 5803.167,
}

_assist = HighlandStartAssist(offset=-0.2)
_pit = DryCompoundPit()
_xlim = None


def _clip(v, lo, hi):
    return max(lo, min(hi, v))


def _track_id(obs):
    length = float(obs.get("track_length_m", 0.0) or 0.0)
    return min(TRACK_LENGTHS, key=lambda k: abs(TRACK_LENGTHS[k] - length))


def init(context):
    _base.init(context)
    global _pit, _xlim
    _pit = DryCompoundPit()
    _xlim = None
    try:
        data = np.load(Path(context["weights_dir"]) / "crossover_limits.npz")
        _xlim = (data["s"], data["left"], data["right"])
    except Exception:
        _xlim = None


def act(observation):
    action = _base.act(observation)
    car = observation.get("self") or {}
    phase = observation.get("phase")
    lap = int(car.get("lap", 0) or 0)
    s = float(car.get("s", 0.0) or 0.0)
    track = _track_id(observation)

    action["steer"] = _assist.apply(track, phase, lap, s, float(action.get("steer", 0.0)))

    if track == "crossover":
        _crossover_guard(action, car, s)

    if track == "highland" and lap == 0 and (s > 6400.0 or s < 100.0):
        n = float(car.get("n", 0.0) or 0.0)
        if n > 3.0:
            action["steer"] = _clip(action["steer"] - 0.3 * (n - 3.0), -1.0, 1.0)
        elif n < -3.0:
            action["steer"] = _clip(action["steer"] + 0.3 * (-3.0 - n), -1.0, 1.0)
    if track == "parkland" and os.environ.get("V8_ENABLE_PARKLAND_GUARD") == "1":
        _parkland_guard(action, car, s)
    _launch_assist(action, observation)

    pit, compound = _pit.decide(observation)
    if pit:
        action["pit_request"] = True
        if compound is not None:
            action["pit_compound"] = compound
    return action


_PARK_LINE = None


def _parkland_target(s):
    global _PARK_LINE
    if _PARK_LINE is None:
        p = Path(__file__).resolve().parent.parent / "training" / "data" / "parkland_line.npz"
        if p.exists():
            d = np.load(p)
            _PARK_LINE = (d["s"], d["n"])
        else:
            _PARK_LINE = (np.array([0]), np.array([0.0]))
    s_arr, n_arr = _PARK_LINE
    k = int(float(s) // 2)
    if 0 <= k < len(s_arr):
        return float(n_arr[k])
    return 0.0


def _parkland_guard(action, car, s):
    """Track the platform parkland reference line, not a fixed n limit."""
    n = float(car.get("n", 0.0) or 0.0)
    target = _parkland_target(float(s))
    err = n - target
    if abs(err) > 0.25:
        action["steer"] = _clip(float(action.get("steer", 0.0)) - 0.8 * err, -0.9, 0.9)
    if abs(n) > 5.5:
        action["brake"] = max(float(action.get("brake", 0.0)), 0.5)
        action["throttle"] = min(float(action.get("throttle", 0.0)), 0.0)


def _crossover_guard(action, car, s):
    """Per-s wall-clearance guard learned from 240 real damage retirements.

    Public crossover.json walls do not match the actual collisions, so the
    safe left/right limits are learned per 2 m from frames. We only steer
    when the car exceeds the local limit, then brake if it keeps running
    wide. Elsewhere the base line is untouched (no full-band slowdown).
    """
    global _xlim
    n = float(car.get("n", 0.0) or 0.0)
    if _xlim is None:
        # fallback to the previous fixed band
        if 5250.0 <= s <= 5700.0:
            if n > 2.5:
                action["steer"] = _clip(action["steer"] - 0.8 * (n - 2.5), -0.9, 0.9)
            elif n < -2.5:
                action["steer"] = _clip(action["steer"] + 0.8 * (-2.5 - n), -0.9, 0.9)
        return
    sgrid, left, right = _xlim
    k = int(s // 2)
    if k < 0 or k >= len(sgrid):
        return
    lo, hi = float(left[k]), float(right[k])
    if n > lo:
        action["steer"] = _clip(float(action.get("steer", 0.0)) - 0.8 * (n - lo), -0.9, 0.9)
    elif n < hi:
        action["steer"] = _clip(float(action.get("steer", 0.0)) + 0.8 * (hi - n), -0.9, 0.9)
    if n > lo + 0.5 or n < hi - 0.5:
        action["brake"] = max(float(action.get("brake", 0.0)), 0.15)
        action["throttle"] = min(float(action.get("throttle", 0.0)), 0.5)


def _launch_assist(action, observation):
    """Race lap 0, low speed, clear track ahead: avoid bogging down."""
    if observation.get("phase") != "race":
        return
    car = observation.get("self") or {}
    if int(car.get("lap", 0) or 0) != 0:
        return
    if float(car.get("speed_mps", 0.0) or 0.0) > 12.0:
        return
    if float(action.get("throttle", 0.0)) >= 0.4 or float(action.get("brake", 0.0)) > 0.1:
        return
    for rival in observation.get("rivals") or []:
        gap = float(rival.get("gap_m", 999.0))
        if rival.get("status") == "racing" and 0.0 < gap < 12.0:
            return
    action["throttle"] = max(float(action.get("throttle", 0.0)), 0.7)
    if float(car.get("ers_soc_mj", 0.0) or 0.0) > 0.25:
        action["ers_mode"] = 3




