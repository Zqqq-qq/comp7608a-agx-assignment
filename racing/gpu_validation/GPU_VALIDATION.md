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

## Important

- Do **not** upload this code to the platform; this is a GitHub/GPU
  validation bundle only.
- v8 has never been uploaded to the platform. Platform latest remains v7.
- A CPU 4-lap result is not a platform result.
