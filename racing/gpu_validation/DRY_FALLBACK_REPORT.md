# Dry fallback validation on new platform matches

Scope: verify that `BCPolicy.apply(wet=0)` returns the fallback action
**exactly** on real dry top-3 / 4-lap finishers. This is gating validation,
not a race-performance result.

## Matches

| match | track | wet | top-3 seats | top-3 all 4 laps |
|---|---|---:|---|---|
| `0f001959-cad2-446a-95ab-aebbe655bd87` | crossover | 0.0 | 0,1,2 | yes |
| `61b1e60b-e906-494a-b476-41e381721782` | parkland | 0.0 | 2,5,7 | yes |
| `6b4b3aed-f84e-4d88-878a-ce5499841a86` | parkland | 0.0 | 0,3,4 | yes |

Source: AGX public `python-submissions/recordings/<id>/{static,events,frames}`.
No raw frames or private logs are committed; only hashes and summary below.

## Method

For every racing frame of a top-3 seat:

1. Build the 27-feature vector from the platform frame.
2. Build the 9-field fallback action from the same frame.
3. Call `BCPolicy.apply(features, fallback, wet=0)`.
4. Compare all 9 fields exactly.

## Result

| match | frames/actions | mismatches |
|---|---:|---:|
| 0f001959 | 35,883 | **0** |
| 61b1e60b | 29,747 | **0** |
| 6b4b3aed | 33,305 | **0** |
| **total** | **98,935** | **0** |

`passed: true`.

## Input hashes

| match | frames SHA-256 | static SHA-256 | events SHA-256 |
|---|---|---|---|
| 0f001959 | `d7409542f3545487a7d38c30251bb25e60cfc8fb7a0116c5cb008b95f58a664d` | `28e45458fb4763603336dc171d834408fff5829378ba461bf279e419179c4b5a` | `eb07c3c47b79470b9c62e53e3bd28ce36a84e14de9c203be2622c63db80ff635` |
| 61b1e60b | `7c427b1e7c7899e02ff28bbf5a2ce04c7d8702aa71934f828f33309078df46f6` | `b969bc55a144628fd9a9c9d18e2f5e34eb43f2a62df8b999124c2deae4ee674a` | `12fafba3e8fc3fdb40cdfc149c0134c5ef638f76ff32cba2910146956275bcd0` |
| 6b4b3aed | `e5dce8705ba4959d7f66935d1831275b7e96f1f6c08da3ed7233b89070677578` | `167c96bec36696a515469c86ff486f7b4db1748fa7217dbfe1550db86ec9d134` | `9113bc20051798411e3861e07a3751cbb53dc94cf2f749aec042b2a183c37167` |

## What this proves / does not prove

Proves:

- The dry wet-gating path is intact on 98,935 real top-3 dry actions;
- BC does not alter throttle/brake/steer/ERS/aero/override/pit on dry;
- New dry matches can be used as a regression set without retraining wet BC.

Does not prove:

- Dry race pace or 4-lap completion;
- Wet BC stability (still fails at s≈363 in the 30s GPU run);
- Anything about platform wall damage or official ranking.

Do not feed these dry frames into the wet BC training set; they are a dry
fallback regression set only.
