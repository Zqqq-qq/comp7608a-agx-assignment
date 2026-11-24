"""Offline action comparison: V4.5 log, frozen V4.6, and V4.7.

Actions are fed historical observations. Changed actions do NOT cause updated
trajectory, tyre temperatures, collision states, lap times, or ranking.
"""

import importlib.util
import json
from pathlib import Path
import sys

import agent as candidate


def load_frozen(name, filename):
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).resolve().parent / "v46_reference" / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


v45 = load_frozen("frozen_v45_v47_audit", "agent_v45.py")
v46 = load_frozen("frozen_v46_v47_audit", "agent_v46.py")


def audit(path):
    candidate.init({})
    v46.init({})
    v45.init({})
    stats = {
        "log": Path(path).name,
        "source_hash": None,
        "complete": False,
        "observations": 0,
        "v45_log_mismatches": 0,
        "changed_from_v46": 0,
        "changed_qualifying": 0,
        "changed_race": 0,
        "changed_while_sliding": 0,
        "changed_near_wall": 0,
        "changed_in_pit": 0,
        "changed_wet_over_070": 0,
        "changed_steering": 0,
        "changed_other_fields": 0,
        "max_added_throttle": 0.0,
        "max_brake_release": 0.0,
        "max_target_lift_mps": 0.0,
        "positive_speed_lift_steps": 0,
    }
    for line in Path(path).open(encoding="utf-8"):
        data = json.loads(line)
        if data.get("type") == "metadata":
            stats["source_hash"] = (data.get("participants") or [{}])[0].get(
                "source_hash")
            continue
        if data.get("type") == "export_complete":
            stats["complete"] = bool(data.get("complete"))
            continue
        obs = data.get("observation")
        if obs is None:
            continue
        stats["observations"] += 1
        old = v46.act(obs)
        new = candidate.act(obs)
        legacy = v45.act(obs)
        stats["v45_log_mismatches"] += legacy != data["action"]
        car = obs["self"]
        wet = candidate._weather(obs)
        rows = candidate._road_preview(obs)
        lift = candidate._solo_pace_lift(
            obs, rows, wet, car["speed_mps"], car["n"],
            car["heading_error"])
        stats["max_target_lift_mps"] = max(
            stats["max_target_lift_mps"], lift)
        stats["positive_speed_lift_steps"] += lift > 1e-9
        for key in old:
            if key == "steer":
                stats["changed_steering"] += abs(new[key] - old[key]) > 1e-9
            elif key not in ("throttle", "brake"):
                stats["changed_other_fields"] += new[key] != old[key]
        delta_t = new["throttle"] - old["throttle"]
        delta_b = old["brake"] - new["brake"]
        assert delta_t <= candidate.SOLO_PACE["max_extra_throttle_vs_v46"] + 1e-9
        assert delta_b <= candidate.SOLO_PACE["max_brake_release_vs_v46"] + 1e-9
        stats["max_added_throttle"] = max(stats["max_added_throttle"], delta_t)
        stats["max_brake_release"] = max(stats["max_brake_release"], delta_b)
        if abs(delta_t) > 1e-9 or abs(delta_b) > 1e-9:
            stats["changed_from_v46"] += 1
            stats["changed_qualifying"] += obs["phase"] == "qualifying"
            stats["changed_race"] += obs["phase"] == "race"
            sliding = bool(car.get("front_sliding") or car.get("rear_sliding"))
            stats["changed_while_sliding"] += sliding
            stats["changed_in_pit"] += car.get("pit_state") != 0
            stats["changed_wet_over_070"] += wet >= .70
            stats["changed_near_wall"] += bool(rows) and (
                min(min(r[2], r[3]) for r in rows[:6]) - abs(car["n"])
                <= candidate.SOLO_PACE["minimum_clearance_m"])
    if not stats["complete"] or stats["v45_log_mismatches"]:
        raise AssertionError("Historical V4.5 evidence did not reproduce")
    if any(stats[k] for k in ("changed_while_sliding", "changed_near_wall",
                               "changed_in_pit", "changed_wet_over_070",
                               "changed_steering", "changed_other_fields")):
        raise AssertionError("Protected-state action mismatch")
    for field in ("max_added_throttle", "max_brake_release",
                  "max_target_lift_mps"):
        stats[field] = round(stats[field], 6)
    stats["limitation"] = "off-policy action replay; not a physics or A/B race"
    return stats


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: python3 audit_platform_logs.py log.jsonl ...")
    print(json.dumps([audit(path) for path in sys.argv[1:]], indent=2))
