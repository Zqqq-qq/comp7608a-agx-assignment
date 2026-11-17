"""Validate dry gating on real platform frames.

For every top-3, four-lap finisher in the selected dry matches, feed the
platform-derived features to BCPolicy.apply(wet=0) and assert the returned
9-field action is bit-identical to the fallback action.
"""
import gzip
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "candidate_patch_v8"))
sys.path.insert(0, os.path.join(ROOT, "training"))
from bc_policy import BCPolicy  # noqa: E402
from build_dataset import _features  # noqa: E402
from obs_adapter import frame_to_obs  # noqa: E402

DATA_ROOT = os.environ.get(
    "AGX_DATA_ROOT",
    r"C:\Users\25934\Documents\deepseek-harness\default-workspace\_racing_sim_validation",
)
MATCHES = [
    "0f001959-cad2-446a-95ab-aebbe655bd87",
    "61b1e60b-e906-494a-b476-41e381721782",
    "6b4b3aed-f84e-4d88-878a-ce5499841a86",
]


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def top3(match_dir):
    ev = [json.loads(l) for l in open(os.path.join(match_dir, "events.jsonl"), encoding="utf-8-sig") if l.strip()]
    seats = set()
    for e in ev:
        p = e.get("payload") or {}
        if e.get("kind") == "finished" and p.get("position") in (1, 2, 3) and p.get("lap") == 4:
            seats.update(e.get("seats") or [])
    return seats


def main():
    bc = BCPolicy()
    report = {"matches": [], "frames": 0, "actions": 0, "mismatches": 0, "passed": True}
    for mid in MATCHES:
        d = os.path.join(DATA_ROOT, mid)
        if not os.path.isdir(d):
            report["matches"].append({"match": mid, "status": "not_local"})
            continue
        st = [json.loads(l) for l in open(os.path.join(d, "static.jsonl"), encoding="utf-8-sig") if l.strip()]
        meta = st[0]["metadata"]
        tl = float(meta["track"]["length_m"])
        seats = top3(d)
        frames = 0
        mismatch = 0
        with gzip.open(os.path.join(d, "frames.bin"), "rt", encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                if r.get("phase") != "race":
                    continue
                for car in r.get("cars", []):
                    if car.get("seat") not in seats or car.get("status") != "racing":
                        continue
                    frames += 1
                    fallback = {
                        "throttle": float(car.get("throttle", 0.0)),
                        "brake": float(car.get("brake", 0.0)),
                        "steer": float(car.get("steer", 0.0)),
                        "ers_mode": int(car.get("ers_mode", 1)),
                        "aero_mode": int(car.get("aero_mode", 0)),
                        "override": bool(car.get("override_active", False)),
                        "aid": bool(car.get("aid_active", False)),
                        "pit_request": False,
                        "pit_compound": None,
                    }
                    feat = _features(car, r.get("weather") or {}, tl)
                    out = bc.apply(feat, fallback, wet=0.0, track_id=meta["track"]["id"])
                    if out != fallback:
                        mismatch += 1
                        report["passed"] = False
        report["matches"].append({
            "match": mid, "track": meta["track"]["id"],
            "wet": float((meta.get("forecast") or {}).get("track_wetness", 0.0)),
            "top3_seats": sorted(seats), "frames": frames, "mismatches": mismatch,
            "frames_sha256": digest(os.path.join(d, "frames.bin")),
            "static_sha256": digest(os.path.join(d, "static.jsonl")),
            "events_sha256": digest(os.path.join(d, "events.jsonl")),
        })
        report["frames"] += frames
        report["actions"] += frames
        report["mismatches"] += mismatch
    out = os.path.join(ROOT, "training", "dry_fallback_validation.json")
    json.dump(report, open(out, "w"), indent=1)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()

