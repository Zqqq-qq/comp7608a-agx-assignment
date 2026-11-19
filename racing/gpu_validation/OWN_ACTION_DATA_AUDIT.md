# Own applied-action dataset audit

## Verdict

- **Authentic:** yes, labels are `training.jsonl.applied_action`, not frame
  state controls.
- **Reasonable:** yes for own-car behavior cloning; limited to 20 own runs,
  one car/driver, no top-3 action stream.
- **Timely:** **no longer fresh.** Source logs end at 2026-11-16 16:31;
  the latest public 724 matches contain `is_mine=0`, and public recordings
  do not expose `applied_action`. A refresh needs new own training exports.

## Provenance

- Source: 20 local `training.jsonl` runs.
- Authoritative file: `training/data/own_action_windows_v2.npz`
- SHA-256: `136e7730dce8de35c57582e046351b6bf62dfe940c0c12456b895acef35046b8`
- Shape: `obs=(438,151,27)`, `act=(438,150,6)`.
- Added metadata: `mid`, `seat`, `start_row`, `start_tick`, and per-source
  `training.jsonl` SHA-256 in `own_action_windows_v2.json`.
- Builder: `build_own_action_v2.py`.

The older `own_action_windows.npz` lacked match/row provenance; v2 replaces
it. v1 is not the authoritative training input.

## Alignment check

For 5 random windows, I re-read the exact source row `start_row` and compared:

- `obs[0]` with `_features(observation.self)`: equal;
- `act[0]` with `platform_to_sim(applied_action)`: equal.

The dataset is built at decision t:

```text
obs[t] = observation.self at decision t
act[t] = applied_action at decision t
```

It is not `state_{t+1}` and not frame-state controls.

## State-vs-action separation

Across 438 windows:

| field | mean abs(self - action) | nonzero fraction |
|---|---:|---:|
| throttle | 0.03654 | 41.2% |
| brake | 0.00808 | 27.6% |
| steer | 0.05967 | 99.995% |

This confirms the action labels are not a copy of the observation controls.

## Source timing

| source | latest mtime |
|---|---|
| 8fc99b1b | 2026-11-16 16:31 |
| 90af4a76 | 2026-11-16 16:31 |
| 72f479cc | 2026-11-16 16:31 |
| full set | 20 runs, latest **2026-11-16** |

Current scan: latest 724 public racing matches, `is_mine=0`; public
`frames/events/static` have no per-decision `applied_action`. Therefore the
new public top-3 wet matches (`0f001959`, `6b4b3aed`) can be used as
**features-only holdout**, not action-labelled training data.

## Limits

- Own car only; not top-3 imitation.
- No setup features (ballast/wing/ride) and no heading/yaw in this file.
- 438 windows / 20 runs is small; match-level split required.
- No GPU result follows from this audit.

## Use

- Use v2 for the corrected-label own-action baseline.
- Keep top-3 wet data as holdout only.
- Do not train on top-3 frames as if they were actions.
- Refresh only after new own `training.jsonl` exports are available.
