"""Full 4-lap CPU rollout with wall/damage, from 8fc start."""
import gzip
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "training"))
sys.path.insert(0, os.path.join(ROOT, "candidate_patch_v8"))
sys.path.insert(0, os.environ.get("GPUSIM_REF", r"C:\Users\25934\AppData\Local\Temp\agx_racing_gpusim\agx_racing_gpusim\sim\ref"))
import agent as v8_agent  # noqa: E402
import model as MD  # noqa: E402
import track as TR  # noqa: E402
from adapter import platform_to_sim  # noqa: E402
from bc_policy import BCPolicy  # noqa: E402
from build_dataset import _features  # noqa: E402
from obs_adapter import frame_to_obs, state_to_car  # noqa: E402
from wall_model import WallDamageModel  # noqa: E402

MID = "8fc99b1b-644b-4a5e-b46c-ee5543d9a7b7"
SEAT = 1


def main():
    d = os.path.join(ROOT, MID)
    stj = [json.loads(l) for l in open(os.path.join(d, "static.jsonl"), encoding="utf-8") if l.strip()]
    meta = stj[0]["metadata"]; tid = meta["track"]["id"]; tl = float(meta["track"]["length_m"])
    track = TR.Track(tid)
    ds = meta["cars"][SEAT]["design_summary"]
    design = json.loads(json.dumps(MD.STARTER_DESIGN))
    design["aero"]["front_wing"] = ds["front_wing"]; design["aero"]["rear_wing"] = ds["rear_wing"]
    design["ride_height_mm"]["front"] = ds["ride_height_mm"][0]; design["ride_height_mm"]["rear"] = ds["ride_height_mm"][1]
    design["mass"]["ballast_kg"] = ds["ballast_kg"]; design["mass"]["weight_front_pct"] = ds["weight_front_pct"]
    design["gearbox"]["ratios"] = ds["gear_ratios"]; design["gearbox"]["final_drive"] = ds["final_drive"]
    design["brakes"]["bias_front_pct"] = ds["brake_bias_front_pct"]; design["cooling"]["radiator_opening"] = ds["radiator_opening"]
    design["power_unit"]["fuel_load_kg"] = ds["fuel_load_kg"]; design["power_unit"]["ers_harvest_level"] = ds["ers_harvest_level"]
    design["tyres"]["start_compound"] = ds["start_compound"]
    frames = []
    with gzip.open(os.path.join(d, "frames.bin"), "rt", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r.get("phase") != "race":
                continue
            c = next((x for x in r.get("cars", []) if x.get("seat") == SEAT), None)
            if c and c.get("status") == "racing":
                frames.append((r, c))
    c0 = frames[0][1]; weather = frames[0][0]["weather"]
    v8_agent.init(dict(weights_dir=os.path.join(ROOT, "candidate_patch_v8"), seat=SEAT,
                       contract_id="rsi-racing-4.4", role="driver", seed=0))
    bc = BCPolicy()

    def run(use_bc):
        st = MD.new_state(MD.Car(design, tid), c0["x"], c0["y"], c0["yaw"], c0["speed_mps"],
                          fuel=c0["fuel_kg"], soc=c0["ers_soc_mj"], gear=c0["gear"], t_surf=c0["tyre_temp_c"][0])
        st.vx = c0.get("vx", c0["speed_mps"]); st.vy = c0.get("vy", 0.0); st.r = c0.get("yaw_rate", 0.0); st.delta = c0.get("steer", 0.0)
        st.ts = np.array(c0["tyre_temp_c"], float); st.tc = st.ts - 6.3; st.wear = np.array(c0["tyre_wear"], float)
        st.disc = np.array(c0.get("brake_temp_c", [400, 400, 400, 400]), float)
        st.rh = np.array(c0["ride_height_mm"], float) / 1000.0; st.rhv = np.zeros(2); st.alpha = np.zeros(4)
        _s, _n, _i = track.project(c0["x"], c0["y"]); st.i_trk = _i; st.s = _s; st.n = _n
        car = MD.Car(design, tid); wall = WallDamageModel(tid)
        env = dict(wet=weather.get("track_wetness", 0.0), air=weather.get("air_temp_c", 24.0), trk_t=weather.get("track_temp_c", 30.0))
        laps = 0; prev_s = st.s; steps = 0; prog = 0.0
        while steps < 24000 and laps < 4 and not wall.retired:
            car_d = state_to_car(st, c0, model_car=car)
            obs = frame_to_obs(car_d, weather, "race", tl, steps, tid)
            av = v8_agent.act(obs)
            if use_bc:
                feat = _features(car_d, weather, tl)
                ab = bc.apply(feat, av, wet=float(weather.get("track_wetness", 0.0)), gap_ahead=None, track_id=tid)
            else:
                ab = av
            sim, _, _ = platform_to_sim(ab)
            old = st.s
            wall.step(car, track, st, sim, env)
            if wall.retired:
                break
            ds = st.s - old
            if ds < -3000:
                ds += tl
            prog += ds
            if old > tl - 300 and st.s < 300:
                laps += 1
            steps += 1
        return dict(laps=laps, steps=steps, progress_m=round(prog, 1), s=round(st.s, 1),
                    damage=wall.damage, retired=wall.retired, hit_s=wall.hit_s, hit_n=wall.hit_n,
                    speed=round(float(np.hypot(st.vx, st.vy)), 1))

    out = {"match": MID, "v8": run(False), "bc": run(True)}
    json.dump(out, open(os.path.join(ROOT, "training", "four_lap_compare.json"), "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()

