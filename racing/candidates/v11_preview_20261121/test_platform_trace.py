"""Non-simulation compatibility check against a real AGX training export."""

import argparse
import json
import math
from pathlib import Path

import agent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", required=True)
    args = parser.parse_args()

    agent.init({"weights_dir": "."})
    frames = []
    for line in Path(args.log).read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if "observation" not in row:
            continue
        action = agent.act(row["observation"])
        assert set(action) == {"throttle", "brake", "steer", "ers_mode",
                               "aero_mode", "override", "aid", "pit_request", "pit_compound"}
        assert 0 <= action["throttle"] <= 1
        assert 0 <= action["brake"] <= 1
        assert -1 <= action["steer"] <= 1
        assert action["throttle"] == 0 or action["brake"] == 0
        assert all(math.isfinite(action[k]) for k in ("throttle", "brake", "steer"))
        frames.append((row["observation"]["phase"], row["observation"]["self"]["s"], action))

    assert len(frames) > 20, "Insufficient real observations"
    qualifying = [x for x in frames if x[0] == "qualifying"]
    race = [x for x in frames if x[0] == "race"]
    print(json.dumps({
        "real_platform_frames_checked": len(frames),
        "qualifying_frames": len(qualifying),
        "race_frames": len(race),
        "first_qualifying_action": qualifying[0][2] if qualifying else None,
        "first_race_action": race[0][2] if race else None,
        "last_race_action": race[-1][2] if race else None,
        "interpretation": "API/replay check only; NOT a racing simulation or proof of finishing",
    }, indent=2))


if __name__ == "__main__":
    main()
