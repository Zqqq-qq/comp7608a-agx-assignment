# Dry/damp fallback validation (corrected)

Important correction: the earlier report treated `0f001959` and `6b4b3aed`
as dry because their **static forecast** was dry. Their events show wet
race sections (0.5–1.0 wetness). They are **wet** data and are excluded
from the dry fallback set. Their earlier 98,935-action result is retracted
for those two matches.

## Retained match

| match | track | max race wetness | top-3 seats | top-3 all 4 laps |
|---|---|---:|---|---|
| `61b1e60b-e906-494a-b476-41e381721782` | parkland | 0.249972 (damp) | 2,5,7 | yes |

`61b1e60b` is not a pure-dry match; it is a **damp** match below the BC
fallback threshold (wet < 0.3). It validates the fallback path, not dry
race performance.

## Result

For every top-3 racing frame:

1. Build the 27-feature vector from the platform frame.
2. Build the 9-field fallback action from the same frame.
3. Call `BCPolicy.apply(features, fallback, wet=0)`.
4. Compare all 9 fields exactly.

| match | frames/actions | mismatches |
|---|---:|---:|
| 61b1e60b | 29,747 | **0** |
| total | **29,747** | **0** |

`passed: true`.

Input hashes:

- frames `7c427b1e7c7899e02ff28bbf5a2ce04c7d8702aa71934f828f33309078df46f6`
- static `b969bc55a144628fd9a9c9d18e2f5e34eb43f2a62df8b999124c2deae4ee674a`
- events `12fafba3e8fc3fdb40cdfc149c0134c5ef638f76ff32cba2910146956275bcd0`

## What this proves / does not prove

Proves: fallback gating is intact on a 29,747-action damp top-3 sample.

Does not prove: pure-dry behavior, race pace, 4-lap completion, wet BC
stability, or platform damage/ranking.

The wet data `0f001959` and `6b4b3aed` is handled separately in
`NEW_WET_DATA_REPORT.md`.
