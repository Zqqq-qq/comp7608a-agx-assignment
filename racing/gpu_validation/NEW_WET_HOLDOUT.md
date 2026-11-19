# New wet match-level holdout

Status: **holdout only; no training**. Labels in this file are same-frame state controls, not verified `applied_action`; see `BC_LABEL_AUDIT.md`.

## Matches

| match | track | race wetness | top3 seats | all 4 laps |
|---|---|---:|---|---|
| `0f001959-cad2-446a-95ab-aebbe655bd87` | crossover | 0.55–0.60 | 0,1,2 | yes |
| `6b4b3aed-f84e-4d88-878a-ce5499841a86` | parkland | 0.80–1.00 | 0,3,4 | yes |

## Dataset

- `training/data/new_wet_windows.npz`
- 121 windows / 18,150 state-action samples;
- 5s windows, 150 decisions, race frames with wetness ≥0.5 only;
- SHA-256 `2704f7728763dec59fe6414ff7421afbd12bd67784609d0981219d23ae2bcf96`.

No training script reads this file. The current weights were not fitted on
these two matches; they are a match-level holdout.

## Current BC holdout metrics

Not retrained; all 150 steps per window:

| scope | throttle MAE | brake MAE | steer MAE |
|---|---:|---:|---:|
| 0f001959 (9 windows) | 0.07804 | 0.02600 | 0.02379 |
| 6b4b3aed (112 windows) | 0.09034 | 0.02794 | 0.01996 |
| **overall (121)** | **0.08943** | **0.02779** | **0.02024** |

These are open-loop action errors, not closed-loop stability and not a race
result.

## Rules for later use

- Keep both matches out of training until a separate experiment explicitly
  opens them.
- If they are later used for training, keep a different match-level holdout.
- Top-3 cars use different ballast/fuel setups; current BC features do not
  encode setup. Filter or add setup features before mixing.

## Next

Use this holdout only after the lateral-state-aware steering branch exists.
Until then, release verification and v8 e535/a014 four-lap tests have higher
priority.

