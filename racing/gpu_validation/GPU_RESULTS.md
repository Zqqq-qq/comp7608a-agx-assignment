# GPU RaceSim results (reported by Yuxiao)

Status: **reported GPU result, not a platform result and not a 4-lap pass.**
Snapshot: pre-`0140cac`, around `b427ab7` (tick=2*step fix), stock CLI
runner, no runtime monkeypatch, default RaceSim deadline.
GPU: RTX 4060 Laptop 8 GB, WSL2 Ubuntu 20.04, CUDA 12.6; selftests PASS.
Source of numbers: PR #46 comment by @Yuxiao-Liu233, 2026-11-16.

**BC-label caveat (2026-11-19):** the top-3 BC models were trained with
same-frame state controls as labels, not `applied_action`. All BC full /
hybrid / steer-only conclusions in this file are withdrawn as policy
evidence. See `BC_LABEL_AUDIT.md`. v8 results are unaffected.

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

## Independent audit of the delivered logs

I downloaded the attachment linked from the release body:
`agx_stock_gpu_validation_logs.tar.gz` (294,581 B), SHA-256
`FAA3430B612E257A4AAA124592D379F0FA44ACFC299AE63FA278D83DBA45EF2E`.
The same tarball is now attached to the private release
`GPU-Validation-Results-10-Stock-AB-Cases` so the team can download it
directly.

- All 10 JSON summaries match the PR table; every JSONL SHA-256 matches the
  `log_sha256` stored in its JSON.
- All 10 are 0 laps, `status=4`, `retired=true`.
- The raw `max_abs_n` extremes happen **after** the first offtrack. The
  maximum before first offtrack is only 7.642–7.929 m in every case:

| case/policy | valid max abs(n) before first offtrack | raw max abs(n) |
|---|---:|---:|
| 8fc v8 / bc | 7.731 / 7.737 | 13.737 / 12.247 |
| 0bd v8 / bc | 7.706 / 7.826 | 12.777 / 13.642 |
| e535 v8 / bc | 7.929 / 7.727 | 2072.775 / 1027.236 |
| a014 v8 / bc | 7.798 / 7.674 | 142.613 / 1242.905 |
| dry v8 / bc | 7.642 / 7.642 | 11.190 / 11.190 |

So the 2072 m figure is an invalid post-offtrack projection, not a wall
distance. The runner now reports `max_abs_n_valid` and
`n_after_off_steps` separately.

- 8fc v8/BC logs show `steer=+0.9` at step 0, while the platform 8fc
  finisher is at `steer≈0` and remains at `n≈-3.5`. This is the direct
  lead for the early offtrack and is consistent with the Parkland guard
  being the suspect; the bundle now disables that guard by default.
- Local platform-observation check with the guard disabled: v8 outputs
  `steer≈-0.144` at the first race observation and `steer≈+0.144` at the
  exported 8fc state, not full lock. This is a CPU policy check, not a GPU
  result; a GPU rerun is still required.
- Dry v8/BC JSONL hashes are identical, confirming wet gating returns the
  fallback action. It does not imply a dry finish.
- **Setup confound:** these 8fc/0bd runs used a winner initial state
  (seat1/seat4, ballast 40 / fuel 12) with the frozen v8 design (ballast 20 /
  fuel 9). That is not an exact v8 car. The frozen setup matches 8fc seat5,
  whose state is now exported as `8fc_parkland_seat5.json`. The current
  early-offtrack evidence is still dominated by full-lock launch steering,
  but setup isolated A/B has not been run.

## Follow-up after the stock matrix (seat5 clean v8 setup)

Yuxiao ran the current `d4c5207` on 8fc **seat5** (the state matching the
frozen v8 setup), wet=0.765167:

| Run | v8 | BC |
|---|---|---|
| 120 steps (4s) | PASS: status1, start max steer .2036, full-lock 0, first_offtrack null | PASS: status1, start max steer .0303, full-lock 0, first_offtrack null |
| 900 steps (30s) | status1, first_offtrack null, valid max |n| 5.998 | **FAIL at t=12.800s, s=363.353, n=-7.663**; 502 offtrack steps; raw max n 287.964 is post-offtrack projection |

This is the first clean v8-setup launch check; the Parkland guard is off.
It is still not a 4-lap or platform result. BC's 30s offtrack is the next
diagnostic target; compare at **matched s≈363**, not matched time.

## v8 four-lap local GPU milestone (reported)

Yuxiao reported an 18,000-decision-cap run of v8 on 8fc seat5/Parkland/
wet=0.765167 using the `39df74d` instrumented runner:

- `finished=true`, `laps=4`, `status=2`;
- total time **435.233s**, lap times **[110.700, 106.400, 108.167, 109.933]**;
- `first_offtrack=null`, `offtrack_count=0`, valid max |n|=6.125m;
- `start_max_abs_steer=0.2036`, full-lock steps=0;
- log SHA-256 `803fa2bd3a7936a431ae6f97ab43a28ee9df7e7def1f01efd076566e57d5358b`.

This is a **local GPU RaceSim result only**, not a platform result. The
runner summary was buggy: it set `retired=true` for `status=2` before
checking `lap>=4`. Fixed in the current branch: completed laps are checked
first; `status=2` on lap 4 is no longer a retirement. A regression test
`test_four_lap_status2_is_not_retired` covers it.

## Bounded hybrid 900-step diagnostic (reported)

`--policy bc --bc-steer-source v8`, 8fc seat5/Parkland/wet=0.765167,
900 decisions:

- status/retired: 1/false;
- first_offtrack: null; offtrack_count: 0;
- max_abs_n_valid: 5.497m; n_after_off_steps: 0;
- max heading error: 0.13082 rad; max yaw rate: 0.35225 rad/s;
- 0 laps (30s cap); JSONL SHA-256
  `901eb24dbb68751672f7d2c95f321e3c010ca82391738d7cee10d72bf26af30d`.

This matches the earlier local `longitudinal_only` ablation and supports BC
steering as the near-term instability source, but it is a **30s diagnostic**,
not a long-run or 4-lap result. Source files are not yet in the private
release; upload/verification is still pending.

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
