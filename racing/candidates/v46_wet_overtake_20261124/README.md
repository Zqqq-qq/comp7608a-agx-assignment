# AGX Racing V4.6 — experimental passing-lane pilot

**Experimental; platform A/B required.** This is a model-based controller,
not a new reinforcement-learning checkpoint. It starts from the exact V4.5
`v45_reference/agent_v45.py` and does **not** alter the V4.5 speed, brake,
traction guard, ERS, pit decisions, or vehicle design. It changes steering
only when actively attempting to pass a slower car on a wide, nearly straight
road, using only official observation data.

## Why this is a more consequential change

The first genuine V4.5 platform export (log job
`f3fc8871-f9dc-4a23-9155-0436e934656c`, SHA-256 of export file
`9badfaf21bdc7d2f5e9ddad0d4b42ea9cea9e9f5d95ad56f92e2d0d65e7c34ef`)
is Highland, 0.80–1.00 track wetness in race. V4.5 was fourth of ten in
the classification, with 2 laps recorded (status `unclassified` at absolute
time limit), 249.358 s best lap, no recorded action faults and no calculated
track-border crossings from the logged lateral offset.

Among its 23,237 race decisions:

- 14,490 (62.4%) were bound by the existing front-rival target-speed cap;
  the target before traffic averaged about 37.1 m/s versus about 29.2 m/s
  after traffic, but **this difference cannot be interpreted as achievable
  extra speed without avoiding the car ahead**.
- 7,260 (31.2%) had front or rear sliding, especially in heavy rain.
- About 41% used nearly zero acceleration command (`throttle≈0.08`).

Blindly increasing throttle inside the existing 2.5 m lateral proximity
threshold would risk collisions. V4.6 instead attempts to produce a lateral
separation first, and leaves the original longitudinal rival cap untouched.

## Intervention

When the car is stable and moving on a sufficiently wide straight (first
6 preview rows all have small curvature), and a slower rival is roughly
9–29 m ahead in the same lane, the pilot chooses the emptier side and slowly
ramps a temporary target lane offset of at most 2.55 m. It refuses a nearby
occupied side lane, gives up if the road narrows or bends, and exits on slide,
large yaw or heading error, pit activity or a close wall. The offset is kept
while the intended car is nearby and released after passing or timeout.

The action is clamped to **at most ±0.035 normalized steering change in wet
conditions**, or ±0.05 in dry conditions, relative to V4.5. It does not
override the existing throttle/brake traffic cap: once real measured `dn`
exceeds that cap's width, the *unchanged* V4.5 logic automatically allows
more speed if the road and preview permit it.

## Historical off-policy audit

- 9/9 synthetic contract and safety tests passed.
- On the V4.5 Highland wet platform log, reference actions reproduce exactly
  (29,918/29,918). V4.6 alters steering on 3,972 of those historical inputs
  in race, 0 in qualifying or recorded slipping states. There are 24
  candidate passing-intent starts; maximum absolute additional steering
  command is 0.035. Other action fields match V4.5 exactly.
- On historical V4.4 Crossover logs, replaying *counterfactual* V4.6 over
  V4.5 inputs changes 1,360/21,089 and 271/20,605 steering actions;
  historical V4.4 Highland changes zero. These logs **do not contain V4.5
  actions**, so their reference mismatch counts (141/172/73) are expected.

**Off-policy steering replay does not simulate lateral movement.** It cannot
establish that the pass will succeed, avoid contact, improve lap times or
stay on track. The altered trajectory may cause other events, especially in
heavy rain. This is intended for an expendable test account with the proven
V4.5 ZIP kept available for immediate rollback.

## Files and tests

The platform ZIP `platform_v46_overtake_experimental_20261124.zip` contains
only root `agent.py` and `design.json`, no directory entries or model weights.

From this directory:

```bash
python3 -m unittest -v test_v46.py
python3 audit_platform_logs.py /path/to/training-f3fc8871-f9dc-4a23-9155-0436e934656c.jsonl
```

Evaluation should compare Highland and the other tracks by official
qualifying/race lap times, offtrack/collision events and real platform version
IDs, with rank only as a secondary outcome. If this pilot makes contact or
frequent offtrack events, roll back rather than raising steering limits.
