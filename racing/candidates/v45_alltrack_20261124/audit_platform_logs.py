"""Historical action replay for V4.5 against frozen platform V4.4.

This audit CANNOT simulate new trajectories or prove improved lap times.
It checks compatibility and that pace changes stay in the intended states.
"""

import importlib.util
import json
import math
from pathlib import Path
import sys

import agent as candidate

SOURCE = Path(__file__).resolve().parent / "v44_reference" / "agent_v44.py"
spec = importlib.util.spec_from_file_location("v44_audit_baseline", SOURCE)
baseline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(baseline)

PROTECTED = ("steer", "ers_mode", "aero_mode", "pit_request",
             "pit_compound", "override", "aid")


def audit(path):
    baseline.init({})
    candidate.init({})
    stats = {"file": Path(path).name, "observations": 0,
             "logged_v44_mismatches": 0, "changed": 0,
             "changed_qualifying": 0, "changed_race": 0,
             "dry_changed": 0, "wet_changed": 0,
             "speed_target_lift_steps": 0,
             "max_target_lift_mps": 0.,
             "max_throttle_increase": 0., "max_brake_release": 0.,
             "old_pit_requests": 0, "new_pit_requests": 0}
    with Path(path).open(encoding="utf-8") as file:
        for line in file:
            data = json.loads(line)
            obs = data.get("observation")
            if obs is None:
                continue
            stats["observations"] += 1
            old = baseline.act(obs)
            new = candidate.act(obs)
            if old != data["action"]:
                stats["logged_v44_mismatches"] += 1

            for field in PROTECTED:
                if old[field] != new[field]:
                    raise AssertionError("Protected field changed: " + field)
            stats["old_pit_requests"] += int(old["pit_request"])
            stats["new_pit_requests"] += int(new["pit_request"])

            increase = new["throttle"] - old["throttle"]
            release = old["brake"] - new["brake"]
            if increase < -1e-9 or release < -1e-9:
                raise AssertionError("The pilot unexpectedly slows an action")
            if (increase > candidate.V45_LIMITS["max_extra_throttle_vs_v44"]
                    + 1e-6 or
                    release > candidate.V45_LIMITS["max_brake_release_vs_v44"]
                    + 1e-6):
                raise AssertionError(
                    "The candidate exceeded its action limits: "
                    f"file={Path(path).name} step={data.get('step')} "
                    f"extra_throttle={increase:.5f} "
                    f"brake_release={release:.5f}")
            if any(not math.isfinite(new[k]) for k in ("throttle", "brake", "steer")):
                raise AssertionError("A continuous action is non-finite")
            if new["brake"] > 0. and new["throttle"] > 0.:
                raise AssertionError("Brake and throttle simultaneously active")

            car = obs["self"]
            wet = candidate._weather(obs)
            rows = candidate._road_preview(obs)
            n = candidate._float(car.get("n"))
            clearance = (min(min(r[2], r[3]) for r in rows[:3]) - abs(n)
                         if len(rows) >= 3 else -1.)
            fail_closed = (wet >= CORNER_SAFE_WETNESS
                           or bool(car.get("rear_sliding"))
                           or bool(car.get("front_sliding"))
                           or car.get("status") != "racing"
                           or int(candidate._float(car.get("pit_state"), 1.)) != 0
                           or abs(candidate._float(car.get("heading_error"))) > .055
                           or abs(candidate._float(car.get("yaw_rate"))) > .12
                           or clearance < 3.4)
            if fail_closed and new != old:
                raise AssertionError("Unexpected change in unsafe state")

            if new != old:
                stats["changed"] += 1
                phase = obs.get("phase", "unknown")
                key = "changed_race" if phase == "race" else "changed_qualifying"
                stats[key] += 1
                stats["wet_changed" if wet >= .5 else "dry_changed"] += 1
            stats["max_throttle_increase"] = max(
                stats["max_throttle_increase"], increase)
            stats["max_brake_release"] = max(
                stats["max_brake_release"], release)

            speed = candidate._float(car.get("speed_mps"))
            old_speed = baseline._desired_speed(obs, rows, wet, n, speed)
            new_speed = candidate._desired_speed(obs, rows, wet, n, speed)
            lift = new_speed - old_speed
            if lift < -1e-9 or lift > 1.250001:
                raise AssertionError("Speed target changed unexpectedly")
            stats["max_target_lift_mps"] = max(
                stats["max_target_lift_mps"], lift)
            stats["speed_target_lift_steps"] += int(lift > 1e-9)

    if not stats["observations"] or stats["logged_v44_mismatches"]:
        raise AssertionError("The input does not reproduce V4.4 exactly")
    for field in ("max_throttle_increase", "max_brake_release",
                  "max_target_lift_mps"):
        stats[field] = round(stats[field], 5)
    stats["limit"] = "off-policy; cannot predict finishing time or safety"
    return stats


CORNER_SAFE_WETNESS = candidate.CORNER_PILOT["max_wetness"]

if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: python3 audit_platform_logs.py log.jsonl ...")
    print(json.dumps([audit(path) for path in sys.argv[1:]], indent=2))
