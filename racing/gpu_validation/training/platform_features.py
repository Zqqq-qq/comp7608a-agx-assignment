"""Platform observation -> the 27-feature vector used by the BC heads."""
import numpy as np

FEATURES = [
    "speed", "throttle", "brake", "steer", "n", "s_norm", "gear", "rpm",
    "ers_soc", "ers_mode", "aero_mode", "override",
    "t_fl", "t_fr", "t_rl", "t_rr",
    "w_fl", "w_fr", "w_rl", "w_rr",
    "fuel", "g_lat", "g_long", "wetness", "rain", "lap", "compound",
]
COMPOUND = {"soft": 0.0, "medium": 1.0, "hard": 2.0}


def platform_to_features(obs, track_len=None):
    c = obs["self"]
    w = obs.get("weather") or {}
    tl = float(track_len or obs.get("track_length_m") or 1.0)
    tyres = list(c.get("tyre_temp_c", [0, 0, 0, 0]))[:4]
    wear = list(c.get("tyre_wear", [0, 0, 0, 0]))[:4]
    tyres += [0.0] * (4 - len(tyres))
    wear += [0.0] * (4 - len(wear))
    return np.asarray([
        c.get("speed_mps", 0.0),
        c.get("throttle", 0.0),
        c.get("brake", 0.0),
        c.get("steer", 0.0),
        c.get("n", 0.0),
        c.get("s", 0.0) / tl if tl else 0.0,
        c.get("gear", 1) / 8.0,
        c.get("rpm", 0.0) / 13000.0,
        c.get("ers_soc_mj", 0.0) / 4.0,
        c.get("ers_mode", 1) / 3.0,
        c.get("aero_mode", 0),
        1.0 if c.get("override_active") else 0.0,
        *[float(x) / 120.0 for x in tyres],
        *[float(x) for x in wear],
        c.get("fuel_kg", 0.0) / 20.0,
        c.get("g_lat", 0.0) / 5.0,
        c.get("g_long", 0.0) / 5.0,
        w.get("track_wetness", 0.0),
        w.get("rain_intensity", 0.0),
        c.get("lap", 0),
        COMPOUND.get(c.get("compound"), 0.0),
    ], dtype=np.float32)
