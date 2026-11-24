# AGX Racing V4.5 — all-track cautious pace pilot

This is a **platform A/B candidate**, not an established faster policy and not
a newly trained reinforcement-learning model. It starts from the **exact V4.4
source** (`v44_reference/agent_v44.py`, frozen next to this README) and keeps the same formula design and
all-track steering, traction/ERS recovery, wet pit waiver and dry pit strategy.

## Differences from V4.4

- A modest model-based grip/braking speed target lift in moderate preview
  corners, only when the vehicle is well centred, the yaw and heading error
  are small, the surface is mostly dry, and the side clearance is adequate.
- A small release of the distant-rival speed cap in racing only when lateral
  separation, longitudinal gap, dry conditions and car stability all qualify.
- All extra actions are limited **relative to the exact V4.4 command** on the
  same observation: at most `+0.12` throttle and `-0.055` brake. Steering,
  aero, ERS, pit requests and compounds are never altered by this pilot.

The additional corner target is capped at +1.25 m/s compared with V4.4;
no adjustment is made in very wet (`wet >= .65`), sliding, poorly centred,
high-yaw, near-wall or pit states. (Moderately damp, otherwise stable
observations between wet .5 and .65 may be adjusted.)

## Historic platform-log audit (off-policy action replay)

The three recently provided V4.4 logs reproduce all **70,631** frozen V4.4
actions exactly. Compared on those same observations, V4.5 changes **386**
action decisions (0.55%), never changes protected action fields, and stays
inside the target and action limits stated above.

| Platform match | V4.5 changed decisions | Qualifying | Race |
|---|---:|---:|---:|
| Crossover, fifth-place match | 141 / 21,089 | 41 | 100 |
| Crossover, seventh-place match | 172 / 20,605 | 41 | 131 |
| Highland, third-place partial race | 73 / 28,937 | 42 | 31 |

The V4.4 logs were produced by a different action policy. **Replaying only
their recorded observations cannot predict new trajectories, race finishing
position, collisions, offtrack events or lap time.** The pilot affects only a
small fraction of historic decisions, so a material rank improvement is
uncertain. Closed-loop results on the official platform are needed.

## How to submit and assess

The included `platform_v45_safe_corner_traffic_READY_20261124.zip` holds
root-level `agent.py` and `design.json` only;
the ZIP must have **no directory entries**. Submit as a new version and keep
the existing V4.4 ZIP as rollback. On platform matches, compare the track,
weather, qualifying lap, race fastest and total lap time, finishing status,
offtrack/damage events, pit compliance, and opponent field. Do not promote a
candidate based solely on a single rank.

## Local checks

From this folder:

```bash
python3 -m unittest -v test_v45.py
python3 audit_platform_logs.py /path/to/training-3b40d7ec-920f-4ff6-b3c5-7c5f037d8e5e.jsonl /path/to/training-4b48b378-11e6-47b8-9fef-ea3a14b9d875.jsonl /path/to/training-b972db8b-f4cc-407c-8c03-709dc716f743.jsonl
```
