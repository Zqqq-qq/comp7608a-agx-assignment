# BC label audit: state telemetry vs issued action

Status: **current top-3 BC training labels are not proven issued actions.
Treat the existing BC model and its closed-loop results as invalid for policy
claims until retrained on verified `applied_action` labels.**

## Evidence 1: frame controls are state, not command

At 8fc tick 84053:

| source | throttle | brake | steer |
|---|---:|---:|---:|
| frame `car` / `observation.self` | 0.000 | 0.000 | 0.000 |
| `training.jsonl.applied_action` | 0.35801 | 0.000 | -0.14395 |

The frame car fields equal `observation.self`, not the applied action.

Across 1,000 race decisions from 8fc/0bd own logs:

- mean abs difference `self.throttle - action.throttle`: **0.06272 / 0.02366**
- mean abs difference `self.brake - action.brake`: **0.00299 / 0.01110**
- mean abs difference `self.steer - action.steer`: **0.08746 / 0.05438**
- steer differs in **1000/1000** decisions.

## Evidence 2: the top-3 dataset was built from one frame

`build_dataset.py`, `build_recent.py`, `build_launch_windows.py`, and
`build_new_wet.py` all do:

```python
obs.append(_features(car, ...))
act.append(_action(car))
```

Both helpers read `car['throttle']`, `car['brake']`, `car['steer']` from the
same frame. Therefore, for the shipped top-3 datasets:

```text
obs[...,1] == act[...,0]   # throttle
obs[...,2] == act[...,1]   # brake
obs[...,3] == act[...,2]   # steer
```

This is what Yuxiao measured: 18,150/18,150 exact equality in
`new_wet_windows.npz`, and 100% equality in `bc_val_sample.npz`. It is a
property of the builder, not evidence that these are issued actions.

## Consequence

The following models were trained on top-3 **state controls** as targets:

- `bc_model_v2.npz` (brake/steer)
- `throttle_mlp2.npz` / `throttle_mlp3.npz`
- `throttle_start_mlp.npz`

They are still valid as a **telemetry predictor**, not as an action policy.
All BC full / hybrid / steer-only GPU conclusions that depend on these
weights are **withdrawn** as policy evidence. The dry `wet=0` fallback is
unaffected because it returns the v8 action unchanged.

## Corrected data available now

`training/data/own_action_windows_v2.npz` is built from the 20 own
`training.jsonl` runs, and its action comes from `applied_action`:

- 438 windows / 151-state/150-action;
- `obs` controls vs `act` controls differ:
  - throttle mean abs diff 0.03654;
  - brake 0.00808;
  - steer 0.05967, nonzero 99.995%;
- metadata: `own_action_windows_v2.json`;
- SHA-256: `136e7730dce8de35c57582e046351b6bf62dfe940c0c12456b895acef35046b8`.

This is a valid **own-car** applied-action dataset, but not top-3 behavior.

## Missing data

The public top-3 `frames`/`events` do not contain issued controls. Events
contain `energy_mode`, weather, incidents, etc., but no per-decision action
stream. Therefore top-3 action labels cannot be recovered from the current
public recording format.

If a training-only export with `(observation_t, applied_action_t,
heading_error, yaw_rate, setup)` exists, it is the right source. Otherwise,
do not claim a top-3 action BC.

## Next

1. Do not retrain or tune BC on the current top-3 labels.
2. Keep `new_wet_windows` as a feature/behavior holdout only; its actions
   are state telemetry, not commands.
3. Build the corrected baseline from `own_action_windows_v2.npz` with a
   match-level split.
4. Add `heading_error/yaw_rate` only after the label semantics are fixed.
5. Do not use BC GPU results as evidence for policy superiority.

