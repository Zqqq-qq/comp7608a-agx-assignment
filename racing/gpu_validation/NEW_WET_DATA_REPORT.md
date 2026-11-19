# New wet top-3 / 4-lap data (from platform)

The static forecast being dry does not mean the race is dry: weather-change
events can make the race wet. I corrected the earlier misclassification.

## Selected new matches

| match | track | race wetness | top-3 seats | top-3 all 4 laps |
|---|---|---:|---|---|
| `0f001959-cad2-446a-95ab-aebbe655bd87` | crossover | 0.55–0.60 | 0,1,2 | yes |
| `6b4b3aed-f84e-4d88-878a-ce5499841a86` | parkland | 0.80–1.00 | 0,3,4 | yes |

`61b1e60b` is only damp (max 0.25) and is used in the dry/damp fallback
report, not here.

## Built dataset

- `training/data/new_wet_windows.npz`
- 121 windows: 5s / 150 decisions, only frames with wetness ≥0.5;
- tracks: crossover + parkland;
- fields: obs[151,27], act[150,6], reward[150], match/track/seat;
- no raw frames committed; source URLs are public recordings.

## Current BC on this new wet holdout

Using the existing BC weights (no retraining), all 150 steps per window:

| action | MAE |
|---|---:|
| throttle | 0.08943 |
| brake | 0.02779 |
| steer | 0.02024 |

This is a holdout baseline, not a trained result. The actions are same-frame state controls, not verified applied actions; see `BC_LABEL_AUDIT.md`. It does not fix the
closed-loop steering instability seen in GPU; it gives a clean new wet set
for a later lateral-state-aware retrain.

Dataset SHA-256:
`2704f7728763dec59fe6414ff7421afbd12bd67784609d0981219d23ae2bcf96`.
See `NEW_WET_HOLDOUT.md` for the match-level holdout rules.

## Next

- Keep these two matches as a **new match-level holdout**; do not train on
  them yet.
- If used for training later, split by match and keep an independent holdout.
- The top-3 cars use different ballast/fuel setups; current BC features do
  not encode setup. Filter by setup or add setup features before mixing.
- No GPU result is claimed from this data yet.

