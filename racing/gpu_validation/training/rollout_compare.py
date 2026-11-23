"""Adapter + short CPU rollout: v8 base vs wet-gated BC."""
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "candidate_patch_v8"))
sys.path.insert(0, os.path.join(ROOT, "training"))
sys.path.insert(0, r"C:\Users\25934\AppData\Local\Temp\agx_racing_gpusim\agx_racing_gpusim\sim\ref")
import agent as v8_agent  # noqa: E402
from adapter import platform_to_sim  # noqa: E402
from bc_policy import BCPolicy  # noqa: E402
from build_dataset import _features  # noqa: E402
from obs_adapter import frame_to_obs, state_to_car  # noqa: E402
from wall_model import WallDamageModel  # noqa: E402


def st_from(car, T):
    import model as MD
    return MD.new_state(car, T.x[0] if False else 0.0, 0.0, 0.0, 0.0) if False else None


def _gap_ahead(r, seat, s, track_len):
    vals = []
    for x in r.get("cars", []):
        if x.get("seat") == seat or x.get("status") != "racing":
            continue
        ds = (float(x.get("s", 0.0)) - float(s)) % track_len
        if 0.0 < ds < 200.0:
            vals.append(ds)
    return min(vals) if vals else None


def main():
    import model as MD
    import track as TR
    mid = "8fc99b1b-644b-4a5e-b46c-ee5543d9a7b7"
    base = os.path.join(ROOT, "setup_matches", mid)
    if not os.path.exists(os.path.join(base, "static.jsonl")):
        base = os.path.join(ROOT, mid)
    stj = [json.loads(l) for l in open(os.path.join(base, "static.jsonl"), encoding="utf-8") if l.strip()]
    meta = stj[0]["metadata"]
    track = TR.Track(meta["track"]["id"])
    ev = [json.loads(l) for l in open(os.path.join(base, "events.jsonl"), encoding="utf-8") if l.strip()]
    top = []
    for e in ev:
        if e.get("kind") == "finished" and (e.get("payload") or {}).get("position") in (1, 2, 3):
            top.extend(e.get("seats") or [])
    seat = top[0]
    ds = meta["cars"][seat]["design_summary"]
    d = json.loads(json.dumps(MD.STARTER_DESIGN))
    d["aero"]["front_wing"] = ds["front_wing"]; d["aero"]["rear_wing"] = ds["rear_wing"]
    d["ride_height_mm"]["front"] = ds["ride_height_mm"][0]; d["ride_height_mm"]["rear"] = ds["ride_height_mm"][1]
    d["mass"]["ballast_kg"] = ds["ballast_kg"]; d["mass"]["weight_front_pct"] = ds["weight_front_pct"]
    d["gearbox"]["ratios"] = ds["gear_ratios"]; d["gearbox"]["final_drive"] = ds["final_drive"]
    d["brakes"]["bias_front_pct"] = ds["brake_bias_front_pct"]; d["cooling"]["radiator_opening"] = ds["radiator_opening"]
    d["power_unit"]["fuel_load_kg"] = ds["fuel_load_kg"]; d["power_unit"]["ers_harvest_level"] = ds["ers_harvest_level"]
    d["tyres"]["start_compound"] = ds["start_compound"]
    frames = []
    import gzip
    fp = os.path.join(ROOT, "wet_frames", mid, "frames.bin")
    if not os.path.exists(fp):
        fp = os.path.join(ROOT, mid, "frames.bin")
    with gzip.open(fp, "rt", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r.get("phase") != "race":
                continue
            c = next((x for x in r.get("cars", []) if x.get("seat") == seat), None)
            if c and c.get("status") == "racing":
                frames.append((r, c))
    if not frames:
        raise SystemExit("no frames")
    v8_agent.init(dict(weights_dir=os.path.join(ROOT, "candidate_patch_v8"), seat=seat,
                       contract_id="rsi-racing-4.4", role="driver", seed=0))
    bc = BCPolicy()
    weather = frames[0][0]["weather"]
    car0 = frames[0][1]

    # action MAE over real frames
    err_v = []; err_b = []
    for r, c in frames[:100]:
        obs = frame_to_obs(c, r.get("weather") or weather, "race", meta["track"]["length_m"], r.get("tick", 0), meta["track"]["id"])
        av = v8_agent.act(obs)
        feat = _features(c, r.get("weather") or weather, meta["track"]["length_m"])
        _gap = _gap_ahead(r, seat, float(c.get("s", 0.0)), meta["track"]["length_m"])
        ab = bc.apply(feat, av, wet=float((r.get("weather") or {}).get("track_wetness", 0.0)), gap_ahead=_gap, track_id=meta["track"]["id"])
        tgt = np.array([float(c.get("throttle", 0.0)), float(c.get("brake", 0.0)), float(c.get("steer", 0.0))])
        err_v.append(np.abs(np.array([av["throttle"], av["brake"], av["steer"]]) - tgt))
        err_b.append(np.abs(np.array([ab["throttle"], ab["brake"], ab["steer"]]) - tgt))
    err_v = np.stack(err_v).mean(axis=0); err_b = np.stack(err_b).mean(axis=0)

    # rollout (open-loop policy actions, model physics)
    def rollout(use_bc):
        c0 = frames[0][1]
        st = MD.new_state(None, 0, 0, 0, 0) if False else None
        st = MD.new_state(MD.Car(d, meta["track"]["id"]), c0["x"], c0["y"], c0["yaw"], c0["speed_mps"], fuel=c0["fuel_kg"], soc=c0["ers_soc_mj"], gear=c0["gear"], t_surf=c0["tyre_temp_c"][0])
        st.vx = c0.get("vx", c0["speed_mps"]); st.vy = c0.get("vy", 0.0); st.r = c0.get("yaw_rate", 0.0); st.delta = c0.get("steer", 0.0)
        st.ts = np.array(c0["tyre_temp_c"], float); st.tc = st.ts - 6.3; st.wear = np.array(c0["tyre_wear"], float); st.disc = np.array(c0.get("brake_temp_c", [400.0, 400.0, 400.0, 400.0]), float)
        st.rh = np.array(c0["ride_height_mm"], float) / 1000.0; st.rhv = np.zeros(2); st.alpha = np.zeros(4)
        _s0, _n0, _i0 = track.project(c0["x"], c0["y"]); st.i_trk = _i0; st.s = _s0; st.n = _n0
        env = dict(wet=weather.get("track_wetness", 0.0), air=weather.get("air_temp_c", 24.0), trk_t=weather.get("track_temp_c", 30.0))
        car = MD.Car(d, meta["track"]["id"])
        maxn = 0; off = 0; prog = 0.0; wall = WallDamageModel(meta["track"]["id"])
        for i in range(min(150, len(frames) - 1)):
            r, c = frames[i]
            obs = frame_to_obs(state_to_car(st, c, model_car=car), r.get("weather") or weather, "race", meta["track"]["length_m"], r.get("tick", i * 2), meta["track"]["id"])
            av = v8_agent.act(obs)
            if use_bc:
                feat = _features(state_to_car(st, c, model_car=car), r.get("weather") or weather, meta["track"]["length_m"])
                _gap = _gap_ahead(r, seat, float(st.s), meta["track"]["length_m"])
                ab = bc.apply(feat, av, wet=float((r.get("weather") or {}).get("track_wetness", 0.0)), gap_ahead=_gap, track_id=meta["track"]["id"])
            else:
                ab = av
            sim, _, _ = platform_to_sim(ab)
            s0 = float(st.s)
            for _ in range(2):
                wall.step(car, track, st, sim, env)
                if wall.retired:
                    break
            if wall.retired:
                break
            ds = float(st.s) - s0
            if ds < -3000:
                ds += meta["track"]["length_m"]
            prog += ds
            maxn = max(maxn, abs(float(st.n)))
            if st.n > track.wl[st.i_trk] or st.n < -track.wr[st.i_trk]:
                off += 1
        return dict(progress_m=round(prog, 1), maxn=round(maxn, 2), off=off, damage=wall.damage, retired=wall.retired, hit_s=wall.hit_s, hit_n=wall.hit_n)

    out = {
        "match": mid, "track": meta["track"]["id"], "seat": seat,
        "action_mae_vs_recorded": {
            "v8": {"throttle": round(float(err_v[0]), 4), "brake": round(float(err_v[1]), 4), "steer": round(float(err_v[2]), 4)},
            "bc": {"throttle": round(float(err_b[0]), 4), "brake": round(float(err_b[1]), 4), "steer": round(float(err_b[2]), 4)},
        },
        "rollout_v8": rollout(False), "rollout_bc": rollout(True),
    }
    json.dump(out, open(os.path.join(ROOT, "training", "rollout_compare.json"), "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()





