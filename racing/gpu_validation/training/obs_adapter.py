"""Minimal platform-observation adapter for gpusim CPU rollouts.

The platform agent expects a structured observation (self/weather/track).
gpusim frames carry the same physical state but a different container.
This adapter is for offline CPU/GPU rollout only; it is not a platform
submission contract.
"""
import numpy as np


def _car_dict(car):
    return {
        "x": float(car.get("x", 0.0)),
        "y": float(car.get("y", 0.0)),
        "yaw": float(car.get("yaw", 0.0)),
        "speed_mps": float(car.get("speed_mps", 0.0)),
        "vx": float(car.get("vx", car.get("speed_mps", 0.0))),
        "vy": float(car.get("vy", 0.0)),
        "yaw_rate": float(car.get("yaw_rate", 0.0)),
        "steer": float(car.get("steer", 0.0)),
        "n": float(car.get("n", 0.0)),
        "s": float(car.get("s", 0.0)),
        "distance": float(car.get("s", 0.0)),
        "gear": int(car.get("gear", 1)),
        "rpm": float(car.get("rpm", 0.0)),
        "ers_soc_mj": float(car.get("ers_soc_mj", 0.0)),
        "ers_mode": int(car.get("ers_mode", 1)),
        "aero_mode": int(car.get("aero_mode", 0)),
        "override_active": bool(car.get("override_active", False)),
        "override_available": bool(car.get("override_available", car.get("aid_available", False))),
        "aid_active": bool(car.get("aid_active", False)),
        "aid_available": bool(car.get("aid_available", False)),
        "aid_zone": car.get("aid_zone"),
        "aid_mode": car.get("aid_mode", "electrical_override_v1"),
        "tyre_temp_c": list(car.get("tyre_temp_c", [80.0, 80.0, 80.0, 80.0])),
        "tyre_wear": list(car.get("tyre_wear", [0.0, 0.0, 0.0, 0.0])),
        "brake_temp_c": list(car.get("brake_temp_c", [400.0, 400.0, 400.0, 400.0])),
        "fuel_kg": float(car.get("fuel_kg", 0.0)),
        "pu_temp_c": float(car.get("pu_temp_c", 80.0)),
        "ride_height_mm": list(car.get("ride_height_mm", [40.0, 75.0])),
        "g_lat": float(car.get("g_lat", 0.0)),
        "g_long": float(car.get("g_long", 0.0)),
        # derived platform fields not present in gpusim frames; conservative
        # road-car defaults so the official base can run offline.
        "throttle": float(car.get("throttle", 0.0)),
        "brake": float(car.get("brake", 0.0)),
        "brake_force_max_n": float(car.get("brake_force_max_n", 30000.0)),
        "effective_mass_kg": float(car.get("effective_mass_kg", 700.0 + car.get("fuel_kg", 0.0))),
        "drag_n": float(car.get("drag_n", 0.0)),
        "rolling_resistance_n": float(car.get("rolling_resistance_n", 100.0)),
        "downforce_n": float(car.get("downforce_n", 0.0)),
        "drive_force_n": [float(x) for x in car.get("drive_force_n", [0.0, 0.0, 0.0, 0.0])] if isinstance(car.get("drive_force_n", None), (list, tuple)) else [0.0, 0.0, 0.0, 0.0],
        "front_sliding": bool(car.get("front_sliding", False)),
        "rear_sliding": bool(car.get("rear_sliding", False)),
        "heading_error": float(car.get("heading_error", 0.0)),
        "z": float(car.get("z", 0.0)),
        "lap": int(car.get("lap", 0)),
        "compound": str(car.get("compound", "soft")),
        "pit_stops": int(car.get("pit_stops", 0)),
        "pit_state": int(car.get("pit_state", 0)),
        "status": str(car.get("status", "racing")),
        "position": int(car.get("position", 0)),
    }


def frame_to_obs(car, weather, phase, track_length_m, tick, track_id):
    """Frame/state dict -> platform-like observation."""
    return {
        "self": _car_dict(car),
        "weather": {
            "track_wetness": float(weather.get("track_wetness", 0.0)),
            "rain_intensity": float(weather.get("rain_intensity", 0.0)),
            "air_temp_c": float(weather.get("air_temp_c", 24.0)),
            "track_temp_c": float(weather.get("track_temp_c", 30.0)),
            "condition": str(weather.get("condition", "dry")),
        },
        "rivals": [],
        "phase": str(phase),
        "track_length_m": float(track_length_m),
        "track_id": str(track_id),
        "tick": int(tick),
        "decision": int(tick // 2),
        "laps_total": 4,
    }


def state_to_car(st, car=None, model_car=None):
    """MD.State -> frame-like car dict for features/obs.

    If model_car is supplied, fill the platform-derived fields from the
    reference model state (mass, aero, rolling resistance, drive force).
    """
    out = getattr(st, "out", None) or {}
    df = float(out.get("df", 0.0) or 0.0)
    drag = float(out.get("drag", 0.0) or 0.0)
    fx_raw = out.get("fx", 0.0)
    if hasattr(fx_raw, "__len__"):
        fx = float(np.sum(fx_raw))
    else:
        fx = float(fx_raw or 0.0)
    m = float(getattr(model_car, "m_dry", 700.0)) + float(getattr(st, "fuel", 0.0))
    roll = 0.012 * (m * 9.80665 + df) if model_car is not None else 0.0
    d = {
        "x": float(st.x), "y": float(st.y), "yaw": float(st.yaw),
        "speed_mps": float(np.hypot(st.vx, st.vy)),
        "vx": float(st.vx), "vy": float(st.vy),
        "yaw_rate": float(st.r), "steer": float(st.delta),
        "n": float(st.n), "s": float(st.s), "gear": int(st.gear),
        "rpm": float(getattr(st, "rpm", 0.0)),
        "ers_soc_mj": float(getattr(st, "soc", 0.0)),
        "ers_mode": int(getattr(st, "ers_mode", 1)),
        "aero_mode": int(getattr(st, "aero_mode", 0)),
        "override_active": bool(getattr(st, "override", False)),
        "tyre_temp_c": [float(x) for x in getattr(st, "ts", [80, 80, 80, 80])],
        "tyre_wear": [float(x) for x in getattr(st, "wear", [0, 0, 0, 0])],
        "brake_temp_c": [float(x) for x in getattr(st, "disc", [400, 400, 400, 400])],
        "fuel_kg": float(getattr(st, "fuel", 0.0)),
        "ride_height_mm": [float(x) * 1000.0 for x in getattr(st, "rh", [0.04, 0.075])],
        "g_lat": float(getattr(st, "ay_f", 0.0)) / 9.80665,
        "g_long": float(getattr(st, "ax_f", 0.0)) / 9.80665,
        "lap": int(getattr(st, "lap", 0)),
        "compound": str(getattr(st, "compound", "soft")),
        "pit_stops": int(getattr(st, "pit_stops", 0)),
        "pit_state": 0,
        "status": "racing",
    }
    if car is not None:
        for k in ("x", "y", "yaw", "speed_mps", "vx", "vy", "yaw_rate", "steer",
                  "n", "s", "gear", "tyre_temp_c", "tyre_wear", "brake_temp_c",
                  "fuel_kg", "ride_height_mm", "g_lat", "g_long", "lap",
                  "compound", "pit_stops"):
            if k in car:
                d[k] = car[k]
        d["distance"] = d["s"]
    if model_car is not None:
        d.update({
            "brake_force_max_n": 56000.0,
            "effective_mass_kg": m,
            "drag_n": drag,
            "rolling_resistance_n": roll,
            "downforce_n": df,
            "drive_force_n": [max(0.0, fx * k) for k in (0.8, 1.0, 1.1, 1.2)],
            "z": float(getattr(car, "z", 0.0)) if car is not None else 0.0,
        })
    return d
