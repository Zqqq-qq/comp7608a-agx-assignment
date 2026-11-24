"""Off-policy replay safety checks for the V4.6 passing-lane pilot.

New steering inputs do not change recorded V4.5 trajectories: this is NOT a
closed-loop simulation and does NOT establish safe passing or faster laps.
"""

import importlib.util
import json
import math
from pathlib import Path
import sys

import agent as candidate

SOURCE = Path(__file__).resolve().parent / "v45_reference" / "agent_v45.py"
spec = importlib.util.spec_from_file_location("v45_audit_reference", SOURCE)
baseline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(baseline)


def audit(path):
    candidate.init({})
    baseline.init({})
    counts = {"log": Path(path).name, "observations": 0,
              "frozen_v45_log_mismatches": 0,
              "changed_steer": 0, "changed_in_qualifying": 0,
              "changed_while_sliding": 0, "changed_in_race": 0,
              "pass_start_events": 0, "max_abs_steer_delta": 0.,
              "max_abs_offset_m": 0.,
              "pass_offset_nonzero_steps": 0,
              "pass_state_active_steps": 0,
              "protected_action_mismatches": 0}
    last_pass = None
    metadata_hash = None
    completed = False
    for line in Path(path).open(encoding="utf-8"):
        d = json.loads(line)
        if d.get("type") == "metadata":
            participants = d.get("participants") or []
            metadata_hash = participants[0].get("source_hash") if participants else None
            continue
        if d.get("type") == "export_complete":
            completed = bool(d.get("complete"))
            continue
        obs = d.get("observation")
        if obs is None:
            continue
        counts["observations"] += 1
        v45 = baseline.act(obs)
        v46 = candidate.act(obs)
        if v45 != d["action"]:
            counts["frozen_v45_log_mismatches"] += 1
        for field in v45:
            if field != "steer" and v45[field] != v46[field]:
                counts["protected_action_mismatches"] += 1
                raise AssertionError("Unexpected changed action field: " + field)
        delta = v46["steer"] - v45["steer"]
        allowed = (candidate.PASSING["maximum_abs_steer_change_wet"]
                   if candidate._weather(obs) >= .6 else
                   candidate.PASSING["maximum_abs_steer_change_dry"])
        if not math.isfinite(delta) or abs(delta) > allowed + 1e-9:
            raise AssertionError("Excessive steering deviation")
        car = obs["self"]
        rows = candidate._road_preview(obs)
        if abs(delta) > 1e-9:
            counts["changed_steer"] += 1
            counts["changed_in_qualifying"] += obs["phase"] == "qualifying"
            counts["changed_in_race"] += obs["phase"] == "race"
            sliding = bool(car.get("front_sliding") or car.get("rear_sliding"))
            counts["changed_while_sliding"] += sliding
            assert obs["phase"] == "race" and not sliding
            assert car["status"] == "racing" and int(car["pit_state"]) == 0
            assert len(rows) >= 6
            assert min(min(r[2], r[3]) for r in rows[:6]) >= 6.0
            assert max(abs(r[1]) for r in rows[:6]) < .014
        counts["max_abs_steer_delta"] = max(
            counts["max_abs_steer_delta"], abs(delta))
        counts["max_abs_offset_m"] = max(
            counts["max_abs_offset_m"],
            abs(candidate._passing_progress_n))
        counts["pass_offset_nonzero_steps"] += (
            abs(candidate._passing_progress_n) > 1e-10)
        counts["pass_state_active_steps"] += candidate._passing_seat is not None
        if last_pass is None and candidate._passing_seat is not None:
            counts["pass_start_events"] += 1
        last_pass = candidate._passing_seat

    if not completed:
        raise AssertionError("Source export incomplete")
    counts["source_hash"] = metadata_hash
    counts["max_abs_steer_delta"] = round(counts["max_abs_steer_delta"], 6)
    counts["max_abs_offset_m"] = round(counts["max_abs_offset_m"], 4)
    counts["limitation"] = "off-policy; no updated trajectories or collisions"
    return counts


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: python3 audit_platform_logs.py log.jsonl ...")
    print(json.dumps([audit(path) for path in sys.argv[1:]], indent=2))
