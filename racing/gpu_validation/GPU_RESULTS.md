# GPU RaceSim results (reported by Yuxiao)

Status: **reported GPU result, not a platform result and not a 4-lap pass.**
Snapshot: pre-`0140cac`, around `b427ab7` (tick=2*step fix), stock CLI
runner, no runtime monkeypatch, default RaceSim deadline.
GPU: RTX 4060 Laptop 8 GB, WSL2 Ubuntu 20.04, CUDA 12.6; selftests PASS.
Source of numbers: PR #46 comment by @Yuxiao-Liu233, 2026-11-16.

## Top line

- 10/10 executions completed and produced JSON + JSONL; none is `not_run`.
- **0/10 finished four laps.**
- Every run: `laps=0, finished=false, retired=true, status=4`.
- `status=4` is RaceSim's stagnation/progress rule, **not** a platform
  wall-damage flag.
- `damage=null` and `lap_times_s=[]` in all runs; no measured
  `first_hit_s/n` exists. `first_offtrack` is the runner's track-width
  proxy, not a collision location.

## Per-case (original snapshot)

| Case | Wet | Policy | Laps | Max abs(n) m | First offtrack (t s; s m; n m) | Offtrack steps | Sim time s |
|---|---:|---|---:|---:|---|---:|---:|
| 8fc parkland | 0.765167 | v8 | 0/4 | 13.737 | 2.500; 13.982; 7.731 | 1154 | 40.967 |
| 8fc parkland | 0.765167 | bc | 0/4 | 12.247 | 2.467; 13.881; 7.737 | 1155 | 40.967 |
| 0bd parkland | 0.346639 | v8 | 0/4 | 12.777 | 3.767; 30.799; 7.706 | 1116 | 40.967 |
| 0bd parkland | 0.346639 | bc | 0/4 | 13.642 | 3.567; 31.755; 7.826 | 1122 | 40.967 |
| e535 highland | 0.700000 | v8 | 0/4 | 2072.775 | 6.333; 139.392; 7.929 | 1039 | 40.967 |
| e535 highland | 0.700000 | bc | 0/4 | 1027.236 | 7.567; 204.971; 7.727 | 1002 | 40.967 |
| a014 crossover | 0.700000 | v8 | 0/4 | 142.613 | 9.267; 255.966; 7.798 | 1772 | 69.967 |
| a014 crossover | 0.700000 | bc | 0/4 | 1242.905 | 7.633; 205.254; 7.674 | 4720 | 164.967 |
| dry parkland | 0.000000 | v8 | 0/4 | 11.190 | 2.100; 16.513; 7.642 | 1166 | 40.967 |
| dry parkland | 0.000000 | bc | 0/4 | 11.190 | 2.100; 16.513; 7.642 | 1166 | 40.967 |

The Highland/Crossover `max_abs_n` values up to 2072.775 m are reported
verbatim; they warrant a track-projection/trajectory review and are not
proof of wall-damage amount.

## Log identity (reported paths, not uploaded)

Base path on the runner's WSL machine:
`/mnt/g/HKU/AGX-Racing/PR46-new/racing/gpu_validation/`

| Case | Policy | Relative path | SHA-256 |
|---|---|---|---|
| 8fc | v8 | `results/8fc/v8.jsonl` | `3a99cf6cab7c17cf578761fa8d6f43e6f65589dcfdde032d02eacd6ff1e89163` |
| 8fc | bc | `results/8fc/bc.jsonl` | `eb1cfabfedd6ee007f0b0e8bf87fe60784873fedc44b754717c9760147dee28b` |
| 0bd | v8 | `results/0bd/v8.jsonl` | `46e45ba89c63f264aa0d3df5043b937a62346d44178734f35e054e4836dbddf2` |
| 0bd | bc | `results/0bd/bc.jsonl` | `b23abb0362bf0607484f1e014e57a22cd7f90b94b8d39acd449976f0421e2480` |
| e535 | v8 | `results/e535/v8.jsonl` | `ca0de0651f4d346d430fd66fe9977a1baa5a429c8caf38578b929d095f7b679f` |
| e535 | bc | `results/e535/bc.jsonl` | `c5faf3671d614bea044b5fa9e5b0d9fc3479a954ddd6d01ddf1d5b27db56f30b` |
| a014 | v8 | `results/a014/v8.jsonl` | `6c170ebdb5b5e4c05fd746349131c2a99f2aa991f36c2857479915a7a3a8b0b1` |
| a014 | bc | `results/a014/bc.jsonl` | `3da61e590be684eec6cafca20971e7191621f047adf65d272fcc36c38f9f0028` |
| dry | v8 | `results/dry_parkland/v8.jsonl` | `e391418be47d6bdd782bf72a1a0530a1573c07871e80d37e17c9a4f43211365f` |
| dry | bc | `results/dry_parkland/bc.jsonl` | `e391418be47d6bdd782bf72a1a0530a1573c07871e80d37e17c9a4f43211365f` |

Dry v8/BC hash equality is consistent with `BCPolicy.apply(wet=0)` returning
the fallback action; it does not mean the dry case finished.

## What this does and does not prove

- Proves: the original-snapshot matrix ran; stock v8 and BC both fail to
  complete 4 laps in this GPU RaceSim; dry gating is identical.
- Does not prove: a platform 4-lap result, platform wall damage, or that
  `0140cac` prev-action/guard changes work. Those need an independent rerun.
- Do not upload v8 to the platform based on this table.

## Follow-up after this table

The GPU diagnostics showed the original v8 internal `_parkland_guard` was
active in these runs, while disabling it produced a stable 180 s baseline
(Yuxiao's local ablation). The validation bundle now **disables the
Parkland guards by default** (v8 opt-in with `V8_ENABLE_PARKLAND_GUARD=1`;
BC uses `parkland_guard=False`) and fills current throttle/brake/mode from
`prev_action`. These are post-table changes and are **not** what this table
measured; a new versioned GPU rerun is required.
