"""GPU RaceSim 4-lap A/B runner for v8 vs wet BC.

Requires the third-party gpusim package built on the GPU host:
  bash sim/gpu/build.sh
  python sim/gpu/selftest.py

Usage (one case/policy per process is safest on 8 GB):
  python gpu_runner.py --track parkland --wet 0.7 --policy v8
  python gpu_runner.py --track parkland --wet 0.7 --policy bc

The runner uses the official start grid, the frozen v8 design, and a
single car. It is an A/B runner, not a platform-ranked match.
"""
import argparse
import hashlib
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
GPUSIM_ROOT = os.environ.get("GPUSIM_ROOT", HERE)
sys.path.insert(0, os.path.join(GPUSIM_ROOT, "sim", "gpu"))
sys.path.insert(0, os.path.join(GPUSIM_ROOT, "sim", "ref"))
sys.path.insert(0, os.path.join(HERE, "candidate_patch_v8"))
sys.path.insert(0, os.path.join(HERE, "training"))
import model as MD  # noqa: E402
from track import Track  # noqa: E402
from race import RaceSim, OBS2_NAMES  # noqa: E402
import agent as v8_agent  # noqa: E402
from bc_policy import BCPolicy  # noqa: E402
from platform_features import platform_to_features  # noqa: E402

IX = {k: i for i, k in enumerate(OBS2_NAMES)}


def _f(o, k):
    return float(o[IX[k]])


def obs2_to_platform(o, track_len, wet):
    """Map one OBS2 row to the v8 platform-observation dict.

    Rivals are intentionally empty in this single-car A/B runner; this is
    not a traffic simulation. The purpose is wall/line/4-lap validation.
    """
    return {
        "self": {
            "x": _f(o, "x"), "y": _f(o, "y"), "yaw": _f(o, "yaw"),
            "speed_mps": _f(o, "speed"), "vx": _f(o, "vx"), "vy": _f(o, "vy"),
            "yaw_rate": _f(o, "yaw_rate"), "steer": _f(o, "steer"),
            "n": _f(o, "n"), "s": _f(o, "s"), "distance": _f(o, "s"),
            "gear": int(_f(o, "gear")), "rpm": _f(o, "rpm"),
            "ers_soc_mj": _f(o, "soc"), "ers_mode": 1, "aero_mode": 0,
            "override_active": False, "override_available": True,
            "aid_active": False, "aid_available": True,
            "tyre_temp_c": [_f(o, "ts0"), _f(o, "ts1"), _f(o, "ts2"), _f(o, "ts3")],
            "tyre_wear": [_f(o, "wear0"), _f(o, "wear1"), _f(o, "wear2"), _f(o, "wear3")],
            "brake_temp_c": [_f(o, "disc0"), _f(o, "disc1"), _f(o, "disc2"), _f(o, "disc3")],
            "fuel_kg": _f(o, "fuel"), "pu_temp_c": _f(o, "pu_t"),
            "ride_height_mm": [_f(o, "rh_f_mm"), _f(o, "rh_r_mm")],
            "g_lat": _f(o, "g_lat"), "g_long": _f(o, "g_long"),
            "lap": int(_f(o, "lap")), "compound": ["soft", "medium", "hard"][int(_f(o, "compound"))],
            "pit_stops": int(_f(o, "pit_stops")), "pit_state": int(_f(o, "pit_state")),
            "status": "racing", "position": int(_f(o, "position")),
            "throttle": 0.0, "brake": 0.0,
            "brake_force_max_n": _f(o, "brake_force_max"),
            "effective_mass_kg": _f(o, "effective_mass"),
            "drag_n": _f(o, "drag"), "rolling_resistance_n": _f(o, "rolling_resistance"),
            "downforce_n": _f(o, "downforce"),
            "drive_force_n": [_f(o, "drive_force0"), _f(o, "drive_force1"),
                              _f(o, "drive_force2"), _f(o, "drive_force3")],
            "front_sliding": bool(_f(o, "front_sliding")), "rear_sliding": bool(_f(o, "rear_sliding")),
            "heading_error": _f(o, "heading_error"), "z": 0.0,
        },
        "weather": {"track_wetness": float(wet), "rain_intensity": 0.0,
                    "air_temp_c": 24.0, "track_temp_c": 30.0, "condition": "wet" if wet >= 0.5 else "dry"},
        "rivals": [], "phase": "race", "track_length_m": float(track_len),
        "track_id": "", "tick": 0, "decision": 0, "laps_total": 4,
    }


def make_sim(track_id, wet, initial_state=None):
    T = Track(track_id)
    design = json.load(open(os.path.join(HERE, "candidate_patch_v8", "design.json"), encoding="utf-8"))["design"]
    sim = RaceSim(1, 1, design, T, 4, "f32")
    car = sim.base_cars[0]
    if initial_state:
        j = json.load(open(initial_state, encoding="utf-8"))
        if j.get("track") != track_id:
            raise ValueError("initial_state track mismatch")
        st0 = j["state"]
        st = MD.new_state(car, st0["x"], st0["y"], st0["yaw"], st0["speed_mps"],
                          fuel=st0["fuel_kg"], soc=st0["ers_soc_mj"], gear=st0["gear"],
                          t_surf=st0["tyre_temp_c"][0])
        st.vx = st0["vx"]; st.vy = st0["vy"]; st.r = st0["yaw_rate"]; st.delta = st0["delta"]
        st.ts = np.array(st0["tyre_temp_c"], float); st.tc = st.ts - 6.3
        st.wear = np.array(st0["tyre_wear"], float); st.disc = np.array(st0["brake_temp_c"], float)
        st.rh = np.array(st0["ride_height_mm"], float) / 1000.0
        st.rhv = np.zeros(2); st.alpha = np.zeros(4)
        s, n, i = T.project(st.x, st.y); st.s = s; st.n = n; st.i_trk = i
        env = dict(wet=float(j["env"]["wet"]), air=float(j["env"]["air"]), trk_t=float(j["env"]["trk_t"]))
        wet = float(j["env"]["wet"])
    else:
        g = T.raw["start_grid"][0]
        st = MD.new_state(car, g["x"], g["y"], g["yaw"], 0.0, t_surf=88.0)
        s, n, i = T.project(st.x, st.y); st.i_trk = i; st.s = s
        env = dict(wet=float(wet), air=24.0, trk_t=30.0)
    sim.set_state(0, st, env)
    sim.rq["status"][0][0] = 1
    sim.rq["pit_cmp"][0][0] = -1
    sim.rq["dist"][0][0] = s - T.L
    sim.upload(); sim.push_race(); sim.snapshot()
    return T, sim, wet


def run(track_id, wet, policy, max_decisions=18000, initial_state=None, log_path=None):
    T, sim, wet = make_sim(track_id, wet, initial_state)
    v8_agent.init(dict(weights_dir=os.path.join(HERE, "candidate_patch_v8"), seat=0,
                       contract_id="rsi-racing-4.4", role="driver", seed=0))
    bc = BCPolicy()
    if log_path is None:
        log_path = f"race_{track_id}_{policy}.jsonl"
    lf = open(log_path, "w", encoding="utf-8")
    sim.race2_step(1)  # fill obs
    trace = []
    max_abs_n = 0.0
    offtrack_count = 0
    first_off = None
    lap_times = []
    last_lap = 0
    last_lap_time = 0.0
    retired = False
    try:
        for step in range(max_decisions):
            o = sim.obs2()[0]
            pobs = obs2_to_platform(o, T.L, wet)
            av = v8_agent.act(pobs)
            if policy == "bc":
                feat = platform_to_features(pobs, T.L)
                ab = bc.apply(feat, av, wet=float(wet), gap_ahead=None, track_id=track_id)
            else:
                ab = av
            sim.host["act"][0] = [ab["throttle"], ab["brake"], ab["steer"],
                                  ab["ers_mode"], ab["aero_mode"], int(bool(ab["override"]))]
            sim.race_step(2)
            sim.pull_race()
            lap = int(sim.rq["lap"][0][0]); status = int(sim.rq["status"][0][0])
            t = step / 30.0
            n = _f(o, "n"); s = _f(o, "s"); speed = _f(o, "speed")
            max_abs_n = max(max_abs_n, abs(n))
            i = T.project(_f(o, "x"), _f(o, "y"))[2]
            off = (n > float(T.wl[i]) - 0.4) or (n < -float(T.wr[i]) + 0.4)
            if off:
                offtrack_count += 1
                if first_off is None:
                    first_off = {"time_s": round(t, 3), "s": round(s, 3), "n": round(n, 3)}
            if lap > last_lap:
                lap_times.append(round(t - last_lap_time, 3))
                last_lap_time = t; last_lap = lap
            rec = {"step": step, "time_s": round(t, 3), "lap": lap, "status": status,
                   "s": round(s, 3), "n": round(n, 3), "speed": round(speed, 3),
                   "offtrack": bool(off),
                   "throttle": round(float(ab["throttle"]), 4),
                   "brake": round(float(ab["brake"]), 4),
                   "steer": round(float(ab["steer"]), 4)}
            lf.write(json.dumps(rec) + "\n")
            if step % 30 == 0:
                trace.append(rec)
            if status != 1:
                retired = True
                break
            if lap >= 4:
                break
        total_time = (step + 1) / 30.0
    finally:
        lf.close()
    log_sha = hashlib.sha256(open(log_path, "rb").read()).hexdigest()
    return {"track": track_id, "wet": wet, "policy": policy, "finished": bool(lap >= 4),
            "laps": lap, "status": status, "retired": retired,
            "damage": None, "damage_source": "not exposed by RaceSim; use platform A/B",
            "max_abs_n": round(max_abs_n, 3), "offtrack_count": offtrack_count,
            "first_offtrack": first_off, "lap_times_s": lap_times,
            "total_time_s": round(total_time, 3), "steps": step + 1,
            "log_path": log_path, "log_sha256": log_sha, "trace": trace}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--track", required=True, choices=["parkland", "highland", "crossover"])
    ap.add_argument("--wet", type=float, required=True)
    ap.add_argument("--policy", required=True, choices=["v8", "bc"])
    ap.add_argument("--initial-state", default="")
    ap.add_argument("--log", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    out = run(a.track, a.wet, a.policy, initial_state=(a.initial_state or None),
              log_path=(a.log or None))
    print(json.dumps({k: v for k, v in out.items() if k != "trace"}, indent=1))
    if a.out:
        json.dump(out, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
