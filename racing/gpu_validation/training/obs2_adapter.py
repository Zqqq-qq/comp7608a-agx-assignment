"""Pure-observation adapter: RaceSim OBS2 row -> v8 platform observation.

This module does not import CUDA/RaceSim, so it can be unit-tested on CPU.
Fields RaceSim does not expose are explicit: aid_zone=None,
aid_available=False, override_available=False.
"""
import numpy as np

OBS2_NAMES = (['dist', 's', 'n', 'heading_error', 'vx', 'vy', 'yaw_rate', 'speed', 'gear', 'rpm', 'soc', 'fuel',
               'ts0', 'ts1', 'ts2', 'ts3', 'wear0', 'wear1', 'wear2', 'wear3', 'steer', 'lap', 'pit_state', 'compound',
               'status', 'pit_stops', 'downforce', 'drag', 'g_long', 'g_lat', 'disc0', 'disc1', 'disc2', 'disc3', 'pu_t',
               'x', 'y', 'yaw', 'drive_force0', 'drive_force1', 'drive_force2', 'drive_force3', 'effective_mass',
               'rolling_resistance', 'brake_force_max', 'front_sliding', 'rear_sliding', 'rh_f_mm', 'rh_r_mm', 'position']
              + ['pv%d_%s' % (k, c) for k in range(1, 25) for c in ('curv', 'grade', 'wl', 'wr', 'zone')]
              + ['rv%d_%s' % (r, c) for r in range(9) for c in ('gap', 'dn', 'speed', 'lap', 'present')])
IX = {k: i for i, k in enumerate(OBS2_NAMES)}


def _f(o, k):
    return float(o[IX[k]])


def obs2_to_platform(o, track_len, wet, tick=0, track_id="", prev_action=None):
    """OBS2 lacks current throttle/brake/mode commands; use the previous
    runner action (the actual command) instead of zero/guessed values."""
    prev = prev_action or {}
    rows = []
    for k in range(1, 25):
        rows.append([15.0 * k, _f(o, "pv%d_curv" % k), _f(o, "pv%d_grade" % k),
                     _f(o, "pv%d_wl" % k), _f(o, "pv%d_wr" % k),
                     _f(o, "pv%d_zone" % k)])
    compound = int(_f(o, "compound"))
    compound = "soft" if compound < 0 else ["soft", "medium", "hard"][min(compound, 2)]
    return {
        "self": {
            "x": _f(o, "x"), "y": _f(o, "y"), "yaw": _f(o, "yaw"),
            "speed_mps": _f(o, "speed"), "vx": _f(o, "vx"), "vy": _f(o, "vy"),
            "yaw_rate": _f(o, "yaw_rate"), "steer": _f(o, "steer"),
            "n": _f(o, "n"), "s": _f(o, "s"), "distance": _f(o, "s"),
            "gear": int(_f(o, "gear")), "rpm": _f(o, "rpm"),
            "ers_soc_mj": _f(o, "soc"),
            "ers_mode": int(prev.get("ers_mode", 1)),
            "aero_mode": int(prev.get("aero_mode", 0)),
            "override_active": bool(prev.get("override", False)),
            "override_available": False,
            "aid_active": False, "aid_available": False, "aid_zone": None,
            "aid_mode": "electrical_override_v1",
            "tyre_temp_c": [_f(o, "ts0"), _f(o, "ts1"), _f(o, "ts2"), _f(o, "ts3")],
            "tyre_wear": [_f(o, "wear0"), _f(o, "wear1"), _f(o, "wear2"), _f(o, "wear3")],
            "brake_temp_c": [_f(o, "disc0"), _f(o, "disc1"), _f(o, "disc2"), _f(o, "disc3")],
            "fuel_kg": _f(o, "fuel"), "pu_temp_c": _f(o, "pu_t"),
            "ride_height_mm": [_f(o, "rh_f_mm"), _f(o, "rh_r_mm")],
            "g_lat": _f(o, "g_lat"), "g_long": _f(o, "g_long"),
            "lap": int(_f(o, "lap")), "compound": compound,
            "pit_stops": int(_f(o, "pit_stops")), "pit_state": int(_f(o, "pit_state")),
            "status": "racing", "position": int(_f(o, "position")),
            "throttle": float(prev.get("throttle", 0.0)),
            "brake": float(prev.get("brake", 0.0)),
            "brake_force_max_n": _f(o, "brake_force_max"),
            "effective_mass_kg": _f(o, "effective_mass"),
            "drag_n": _f(o, "drag"), "rolling_resistance_n": _f(o, "rolling_resistance"),
            "downforce_n": _f(o, "downforce"),
            "drive_force_n": [_f(o, "drive_force0"), _f(o, "drive_force1"),
                              _f(o, "drive_force2"), _f(o, "drive_force3")],
            "front_sliding": bool(_f(o, "front_sliding")),
            "rear_sliding": bool(_f(o, "rear_sliding")),
            "heading_error": _f(o, "heading_error"), "z": 0.0,
        },
        "weather": {"track_wetness": float(wet), "rain_intensity": 0.0,
                    "air_temp_c": 24.0, "track_temp_c": 30.0,
                    "condition": "wet" if wet >= 0.5 else "dry"},
        "rivals": [], "phase": "race", "track_length_m": float(track_len),
        "track_id": str(track_id), "tick": int(tick), "decision": int(tick),
        "laps_total": 4,
        "preview": {"columns": ["distance_m", "curvature_1pm", "grade",
                                 "half_width_left_m", "half_width_right_m", "aero_zone"],
                    "rows": rows},
    }

