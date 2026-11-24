"""Replay old platform observations through V4.6/V4.7/V4.8.

This is a controlled *action audit*, not a closed-loop simulator. Historic
trajectory and placement always belong to the old platform-submitted policy.
"""

import importlib.util
import json
from pathlib import Path
import sys

import agent as v48


def load_frozen(name, filename):
    path = Path(__file__).resolve().parent / "v47_reference" / filename
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


v47 = load_frozen("v47_v48_audit", "agent_v47.py")
v46 = load_frozen("v46_v48_audit", "agent_v46.py")
v45 = load_frozen("v45_v48_audit", "agent_v45.py")


def audit(path):
    v48.init({})
    v47.init({})
    v46.init({})
    v45.init({})
    stat = {
        "file": Path(path).name,
        "job_id": None,
        "seat": None,
        "source_hash": None,
        "export_complete": False,
        "steps": 0,
        "logged_v46_mismatches": 0,
        "logged_v45_mismatches": 0,
        "v48_different_from_v47": 0,
        "changed_throttle": 0,
        "changed_brake": 0,
        "changed_steer": 0,
        "changed_other_fields": 0,
        "changed_qualifying_longitudinal": 0,
        "changed_race_longitudinal": 0,
        "longitudinal_changed_sliding": 0,
        "longitudinal_changed_in_pit": 0,
        "longitudinal_changed_near_wall_3m": 0,
        "longitudinal_changed_close_same_lane_rival": 0,
        "steering_changed_sliding": 0,
        "steering_changed_near_wall_3m": 0,
        "positive_straight_attack": 0,
        "positive_wet_pass_attack": 0,
        "new_passing_intents": 0,
        "v47_passing_intents": 0,
        "max_extra_throttle": 0.,
        "max_brake_release": 0.,
        "max_abs_steering_delta": 0.,
        "max_straight_lift_mps": 0.,
        "max_wet_pass_lift_mps": 0.,
        "old_platform_result": None,
        "phase_steps": {"race": 0, "qualifying": 0},
    }
    prev_v47 = prev_v48 = None
    for line in Path(path).open(encoding="utf-8"):
        record = json.loads(line)
        record_type = record.get("type")
        if record_type == "metadata":
            stat["job_id"] = record.get("job_id")
            participant = (record.get("participants") or [{}])[0]
            stat["source_hash"] = participant.get("source_hash")
            stat["seat"] = participant.get("seat")
            continue
        if record_type == "export_complete":
            stat["export_complete"] = record.get("complete") is True
            continue
        if record_type == "outcome":
            owner = next((c for c in record.get("classification", [])
                          if c.get("seat") == stat["seat"]), None)
            if owner is not None:
                stat["old_platform_result"] = {
                    "position": owner.get("position"),
                    "qualifying_position": owner.get("qualifying_position"),
                    "laps": owner.get("laps"),
                    "fastest_lap": owner.get("fastest_lap"),
                    "status": owner.get("status"),
                    "reason": record.get("reason"),
                }
            continue
        obs = record.get("observation")
        if obs is None:
            continue

        if obs.get("phase") not in ("race", "qualifying"):
            continue
        if obs["phase"] == "qualifying":
            prev_v47 = prev_v48 = None
        stat["steps"] += 1
        stat["phase_steps"][obs["phase"]] += 1
        old = v46.act(obs)
        base = v47.act(obs)
        new = v48.act(obs)
        if old != record.get("action"):
            stat["logged_v46_mismatches"] += 1
        if stat["source_hash"] == (
                "4e50d2d54795daca03061860992aac6e7183e4e904ba7654f919cc6d0caf6e12"):
            if v45.act(obs) != record.get("action"):
                stat["logged_v45_mismatches"] += 1

        if v47._passing_seat is not None and prev_v47 is None:
            stat["v47_passing_intents"] += 1
        if v48._passing_seat is not None and prev_v48 is None:
            stat["new_passing_intents"] += 1
        prev_v47, prev_v48 = v47._passing_seat, v48._passing_seat

        car = obs["self"]
        rows = v48._road_preview(obs)
        wet = v48._weather(obs)
        speed = car["speed_mps"]
        n = car["n"]
        heading = car["heading_error"]
        straight = v48._straight_attack_lift(
            obs, rows, wet, speed, n, heading)
        wetpass = v48._wet_passing_lift(
            obs, rows, wet, speed, n, heading)
        stat["positive_straight_attack"] += straight > 1e-9
        stat["positive_wet_pass_attack"] += wetpass > 1e-9
        stat["max_straight_lift_mps"] = max(
            stat["max_straight_lift_mps"], straight)
        stat["max_wet_pass_lift_mps"] = max(
            stat["max_wet_pass_lift_mps"], wetpass)

        d_throttle = new["throttle"] - base["throttle"]
        d_release = base["brake"] - new["brake"]
        d_steer = abs(new["steer"] - base["steer"])
        stat["max_extra_throttle"] = max(
            stat["max_extra_throttle"], d_throttle)
        stat["max_brake_release"] = max(
            stat["max_brake_release"], d_release)
        stat["max_abs_steering_delta"] = max(
            stat["max_abs_steering_delta"], d_steer)

        longitudinal_change = (abs(d_throttle) > 1e-9
                               or abs(d_release) > 1e-9)
        steering_change = d_steer > 1e-9
        stat["v48_different_from_v47"] += new != base
        stat["changed_throttle"] += abs(d_throttle) > 1e-9
        stat["changed_brake"] += abs(d_release) > 1e-9
        stat["changed_steer"] += steering_change
        stat["changed_other_fields"] += any(
            new[k] != base[k]
            for k in base if k not in ("throttle", "brake", "steer"))
        stat["changed_qualifying_longitudinal"] += (
            longitudinal_change and obs["phase"] == "qualifying")
        stat["changed_race_longitudinal"] += (
            longitudinal_change and obs["phase"] == "race")

        sliding = bool(car.get("front_sliding") or car.get("rear_sliding"))
        in_pit = car.get("pit_state") != 0
        near_wall = (min(min(r[2], r[3]) for r in rows[:6]) - abs(n)
                     < 3.0)
        close_rival = any(
            isinstance(r, dict) and r.get("status") == "racing"
            and 0 < r.get("gap_m", -100) < 15
            and abs(r.get("dn", 0)) < 2.5
            for r in obs.get("rivals") or [])
        stat["longitudinal_changed_sliding"] += longitudinal_change and sliding
        stat["longitudinal_changed_in_pit"] += longitudinal_change and in_pit
        stat["longitudinal_changed_near_wall_3m"] += (
            longitudinal_change and near_wall)
        stat["longitudinal_changed_close_same_lane_rival"] += (
            longitudinal_change and close_rival)
        stat["steering_changed_sliding"] += steering_change and sliding
        stat["steering_changed_near_wall_3m"] += steering_change and near_wall
        if new["throttle"] > 1e-9 and new["brake"] > 1e-9:
            raise AssertionError("V4.8 simultaneously throttled and braked")
        if d_throttle > .24 + 1e-9 or d_release > .075 + 1e-9:
            raise AssertionError("V4.8 broke longitudinal V4.7 diff bounds")

    if not stat["export_complete"]:
        raise AssertionError("Log did not end with export_complete")
    if stat["source_hash"] == (
            "7c42a7ec1579600b51186fb9b3e8a890881688b29eb3c3a87f6b2db02ff8ecbe"
            ) and stat["logged_v46_mismatches"]:
        raise AssertionError("Recorded V4.6 actions do not match frozen V4.6")
    if stat["source_hash"] == (
            "4e50d2d54795daca03061860992aac6e7183e4e904ba7654f919cc6d0caf6e12"
            ) and stat["logged_v45_mismatches"]:
        raise AssertionError("Recorded V4.5 actions do not match frozen V4.5")
    for key in ("longitudinal_changed_sliding", "longitudinal_changed_in_pit",
                "longitudinal_changed_near_wall_3m",
                "longitudinal_changed_close_same_lane_rival",
                "steering_changed_sliding", "steering_changed_near_wall_3m"):
        if stat[key]:
            raise AssertionError(f"Protection regression: {key}={stat[key]}")
    for key, value in list(stat.items()):
        if isinstance(value, float):
            stat[key] = round(value, 6)
    stat["limitation"] = "Off-policy replay only; no new physics/pace/safety result"
    return stat


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("python3 audit_v48.py old_platform.jsonl [...]")
    print(json.dumps([audit(path) for path in sys.argv[1:]], indent=2))
