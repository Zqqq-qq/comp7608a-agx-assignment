"""Compare v8/BC GPU JSONL at matched track position.

Usage:
  python analyze_gpu_logs.py v8.jsonl bc.jsonl --target-s 363.353 --window 20

The runner JSONL contains: step,time_s,lap,status,s,n,speed,offtrack,
throttle,brake,steer. It does NOT contain the full 215-D observation.
"""
import argparse
import json


def load(path):
    with open(path, encoding="utf-8-sig") as f:
        return [json.loads(line) for line in f if line.strip()]


def nearest(rows, target_s):
    return min(rows, key=lambda r: abs(float(r["s"]) - float(target_s)))


def summary(rows):
    off = [r for r in rows if r.get("offtrack")]
    return {
        "rows": len(rows),
        "first_offtrack": off[0] if off else None,
        "offtrack_count": len(off),
        "max_abs_n": max(abs(float(r["n"])) for r in rows),
        "max_abs_n_valid": max(abs(float(r["n"])) for r in rows[:off[0]["step"] + 1]) if off else max(abs(float(r["n"])) for r in rows),
        "final": rows[-1],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("v8")
    ap.add_argument("bc")
    ap.add_argument("--target-s", type=float)
    args = ap.parse_args()
    v8, bc = load(args.v8), load(args.bc)
    out = {"v8": summary(v8), "bc": summary(bc)}
    if args.target_s is not None:
        rv, rb = nearest(v8, args.target_s), nearest(bc, args.target_s)
        keys = ["step", "time_s", "s", "n", "speed", "throttle", "brake", "steer",\n                "steer_actual", "heading_error", "yaw_rate", "offtrack", "status"]
        out["matched_s"] = {"target": args.target_s,
                            "v8": {k: rv.get(k) for k in keys},
                            "bc": {k: rb.get(k) for k in keys}}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()

