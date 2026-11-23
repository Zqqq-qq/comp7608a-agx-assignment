# GPU validation request: v8 wall/line + BC throttle

Branch owner: @QiuQiu-xuan  
Requested by: @QiuQiu-xuan  
Reviewer/runner: @Yuxiao-Liu233  
Status: **CPU-only work; no GPU run has been done.**

## Why this exists

The CPU reference model (`sim/ref/model.py`) is single-car and approximate.
On the 8fc parkland start it reaches `n ≈ 7.95` at `s ≈ 61`, while the
actual platform finisher is at `n ≈ 4.19` at the same s. The CPU wall model
correctly flags that as off-track, so the CPU cannot be used to prove a
4-lap finish. We need a GPU `RaceSim` (or platform A/B) run.

## GPU package (verified)

Private release asset (team-only, private repo):

- URL: https://github.com/Zqqq-qq/comp7608a-agx-assignment/releases/tag/racing-gpusim-20261114
- Asset: `agx_racing_gpusim_20261114.1.tar.gz`
- SHA-256: `5FCB6999480EA9F2FF54C5A0A95B3F09D673D25DD8C33F71DE2364E24225CDD0`
- Size: 2,634,459 bytes

I downloaded the release asset and recomputed the hash; it matches the
original archive. Do not redistribute outside the team.

Build/selftest:

```bash
tar xzf agx_racing_gpusim_20261114.1.tar.gz
cd agx_racing_gpusim
bash sim/gpu/build.sh
python3 sim/gpu/selftest.py
```

## What to validate

Use the **full RaceSim observation/action**, not the CPU frame adapter.

Cases (at minimum):

| case | track | weather | target |
|---|---|---|---|
| 8fc parkland | parkland | wet | 4 laps, no damage |
| 0bd parkland | parkland | wet | 4 laps, no damage |
| e535 highland | highland | wet | 4 laps, no damage |
| a014 crossover | crossover | wet | 4 laps, no damage |
| one dry parkland | parkland | dry | 4 laps, no damage |

Policies:

1. **v8** = `candidate_patch_v8/agent.py` + `design.json` + `plan.npz` +
   `mechanics.npz` + `crossover_limits.npz`.
2. **BC** = `training/bc_policy.py` fed by
   `training/platform_features.py`; wet-gated, dry returns fallback.

For each case record:

- completed laps / retired / damage;
- max `|n|`, `s` and `n` at first damage (if any);
- lap times and total race time;
- dry: BC actions must equal fallback (gating check);
- compare v8 vs BC on the same observations.

## Case setup (fixed, no raw frames needed)

All cases use the **official start grid**, the **frozen v8 design**
(`candidate_patch_v8/design.json`), one car per world, and deterministic
RaceSim (no random seed). This is the same-condition A/B protocol.

| case | track | wet | start |
|---|---|---:|---|
| 8fc winner seat1 | parkland | 0.765167 | `initial_states/8fc_parkland_seat1.json` (ballast40/fuel12; **not** frozen v8 setup) |
| 8fc v8 seat5 | parkland | 0.765167 | `initial_states/8fc_parkland_seat5.json` (ballast20/fuel9; matches frozen v8 setup) |
| 0bd winner seat4 | parkland | 0.346639 | `initial_states/0bd_parkland_seat4.json` (winner setup; not frozen v8) |
| e535 | highland | 0.70 | official grid P1 (not an exact match replay) |
| a014 | crossover | 0.70 | official grid P1 (not an exact match replay) |
| dry-parkland | parkland | 0.00 | official grid P1 (not an exact match replay) |

8fc and 0bd are now **different initial states** (different seat, grid slot,
fuel/wetness), not two runs of the same grid state. e535/a014/dry are still
same-condition grid cases; do not call them exact match replays.

Setup/state matching: the frozen v8 design is ballast 20 / fuel 9 and matches
8fc seat5, not winner seat1 (ballast 40 / fuel 12). For a clean v8-setup
test, use `8fc_parkland_seat5.json`; for an exact winner replay, use seat1
and the winner design. Mixing seat1 state with v8 design confounds setup.

The exact 8fc initial state is now exported (no raw frames):

- `initial_states/8fc_parkland_seat1.json`
- `initial_states/README.md` has the `RaceSim.set_state` snippet
- state: x=-497.474, y=-923.425, yaw=-4.69387, speed=0, s=5794.9305,
  n=-3.500, fuel=12.0, soft, wet=0.765167

For the first A/B, official start grid is still fine; use the exported state
when you need to reproduce 8fc exactly. Do not commit raw frames.

## Executable GPU runner

`gpu_runner.py` uses the real `RaceSim` API (`obs2()`, `host['act']`,
`race_step(2)`, `rq['lap']/['status']`):

```bash
export GPUSIM_ROOT=/path/to/agx_racing_gpusim
export GPUSIM_REF="$GPUSIM_ROOT/sim/ref"

python gpu_runner.py --track parkland --wet 0.765167 \
  --initial-state initial_states/8fc_parkland_seat1.json \
  --policy v8 --out v8_8fc.json --log v8_8fc.jsonl
python gpu_runner.py --track parkland --wet 0.765167 \
  --initial-state initial_states/8fc_parkland_seat1.json \
  --policy bc --out bc_8fc.json --log bc_8fc.jsonl
```

Clean v8-setup launch check (use seat5, 120 decisions):

```bash
python gpu_runner.py --track parkland --wet 0.765167 \
  --initial-state initial_states/8fc_parkland_seat5.json \
  --policy v8 --max-decisions 120 --out v8_seat5_120.json --log v8_seat5_120.jsonl
python gpu_runner.py --track parkland --wet 0.765167 \
  --initial-state initial_states/8fc_parkland_seat5.json \
  --policy bc --max-decisions 120 --out bc_seat5_120.json --log bc_seat5_120.jsonl
```

Acceptance for this 120-step check: `start_max_abs_steer < 0.5`,
`start_full_lock_steps == 0`, `first_offtrack == null`, `status == 1`.
Only after that should a longer run/4-lap test be attempted.

Bounded hybrid branch (BC longitudinal + v8 steer):

```bash
python gpu_runner.py --track parkland --wet 0.765167 \
  --initial-state initial_states/8fc_parkland_seat5.json \
  --policy bc --bc-steer-source v8 --max-decisions 900 \
  --out bc_v8steer_900.json --log bc_v8steer_900.jsonl
```

`--bc-steer-source bc` is the default full BC; `v8` keeps the fallback
steer and only applies BC throttle/brake. This is a diagnostic branch, not
a proven policy.

For 0bd use `--wet 0.346639 --initial-state initial_states/0bd_parkland_seat4.json`.
For e535/a014/dry use official grid and their wet values. The runner writes
a full JSONL decision log, returns `max_abs_n`, `max_abs_n_valid`,
`start_max_abs_steer`, `start_full_lock_steps`, `max_abs_heading_error`,
`max_abs_yaw_rate`, `first_offtrack`, lap times,
total time and log SHA-256; `damage` is null because RaceSim does not expose
a platform damage flag.

## Observation adapter semantics

`training/obs2_adapter.py` maps one RaceSim OBS2 row to the v8 platform
observation without importing CUDA:

- `preview.rows` = `[15*k, pvK_curv, pvK_grade, pvK_wl, pvK_wr, pvK_zone]`;
  base_agent reads row[1] as curvature and row[2] as grade.
- `tick` is the 60 Hz physics tick (official observation increments by 2
  per decision); the runner passes `tick=2*step`. `decision` is set to the
  same tick-relative count. It is not fixed at 0.
- `aid_zone=None`, `aid_available=False`, `override_available=False`:
  OBS2 does not expose the platform aid grant/zone. These are explicit
  "not available" semantics, not fabricated grants.
- `rivals=[]`: this is a single-car A/B runner, not a traffic replay.
- OBS2 does not expose current throttle/brake/ERS/aero commands. The runner
  passes `prev_action` (the command actually applied at the previous
  decision) and the adapter fills those fields from it; the first decision
  falls back to zero. This avoids the previous all-zero BC input mismatch.
- `weather` is the runner's wet value, not a platform forecast replay.
- The v8 wrapper and `BCPolicy.apply` each have a Parkland guard, but they
  are **disabled by default** in this bundle (v8 opt-in with
  `V8_ENABLE_PARKLAND_GUARD=1`; BC uses `parkland_guard=False`). Apply one
  shared guard on the final action instead; do not compare a double-guarded
  arm to a single-guarded arm. The existing ablation in the PR used a local
  variant and is diagnostic only.
- OBS2 throttle/brake/mode fields are filled from the runner's
  `prev_action` (the command actually applied at the previous decision),
  not zero; the first decision uses zero because there is no prior action.

Smoke tests:

```bash
python -m unittest -v test_gpu_adapter.py test_gpu_runner_import.py test_gpu_runner_smoke.py
```

`test_v8_first_step` calls `v8_agent.act()` once on the adapted observation;
`test_fields_and_tick` checks tick 0 -> 248 and `decision` 0 -> 248,
and the official six preview columns.

## Log analysis

When a 900-step BC offtrack appears, compare v8/BC at the same track
position, not the same wall-clock time:

```bash
python training/analyze_gpu_logs.py v8.jsonl bc.jsonl --target-s 363.353
```

It reports first offtrack, valid max |n| before offtrack, final state, and
the nearest row to a target s with throttle/brake/steer/steer_actual/
heading_error/yaw_rate/speed/n.

## Commands

Local code check:

```bash
python -m unittest -v test_adapter.py test_bc_policy.py test_wall_model.py
```

GPU environment:

```bash
export GPUSIM_REF=/path/to/gpusim/sim/ref
python -c "import sys; sys.path.insert(0, '$GPUSIM_REF'); import model, track; print('ok')"
```

`training/wall_model.py`, `training/obs_adapter.py`, and
`training/four_lap_compare.py` read `GPUSIM_REF` (or a local default).
They are CPU/offline helpers; the GPU runner should call `RaceSim` directly
and only reuse `BCPolicy` + `platform_features`.

## Expected return

Please return a JSON or CSV with per-case:

```text
case, policy, laps, finished, damage, retired, max_abs_n,
first_hit_s, first_hit_n, lap_times_s, total_time_s, notes
```

and the raw RaceSim log/replay path for each case. If a case cannot run,
mark it `not_run` with the exact error; do not fill in guessed values.

For logs/replays: keep the raw files in the team's restricted shared storage
(or attach a private release asset), and return only the path + SHA-256 +
summary JSON in the PR. Do not commit private `training.jsonl`, frames, or
large logs to Git.

The runner's `status` field is RaceSim's car status, not a platform damage
flag; report `max_abs_n` and the first `s/n` where it leaves the track
separately, because RaceSim does not expose a legal "wall damage" boolean.

## Important

- Do **not** upload this code to the platform; this is a GitHub/GPU
  validation bundle only.
- v8 has never been uploaded to the platform. Platform latest remains v7.
- A CPU 4-lap result is not a platform result.







