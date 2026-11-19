# GPU validation bundle

Owner: @QiuQiu-xuan (branch `racing/gpu-wall-bc-validation-qiuqiuxuan`)

This directory contains the **code and small models** needed to reproduce the
CPU-only observations and to run the same policies in a GPU `RaceSim`.

It does **not** contain raw frames, `training.jsonl`, or platform logs.

## Layout

```text
gpu_validation/
  GPU_VALIDATION.md          request + exact return format
  GPU_RESULTS.md             reported GPU results + audit
  DRY_FALLBACK_REPORT.md     corrected damp fallback validation (29,747 actions)
  NEW_WET_DATA_REPORT.md     new wet top3/4-lap data (121 windows)
  NEW_WET_HOLDOUT.md         match-level holdout rules + metrics
  RELEASE_VERIFICATION.md    release asset/provenance audit
  BC_LABEL_AUDIT.md          state-vs-action label audit
  OWN_ACTION_DATA_AUDIT.md   own applied_action provenance/freshness
  candidate_patch_v8/        v8 agent + design/plan/mechanics
  training/
    bc_policy.py             wet-gated BC (MLP throttle + ridge brake/steer)
    platform_features.py     platform obs -> BC feature vector
    obs2_adapter.py          RaceSim OBS2 -> v8 platform obs (CPU-testable)
    test_gpu_adapter.py      v8 first-step smoke + tick evolution
    test_gpu_runner_smoke.py runner run() init smoke (prev_action/speed)
    analyze_gpu_logs.py      matched-s JSONL diagnostics (v8 vs BC)
    validate_dry_fallback.py dry top3 fallback regression
    --bc-steer-source v8   bounded BC longitudinal + v8 steer diagnostic
    build_dataset.py         frame feature extractor used by validator
    build_own_action_v2.py   own applied_action v2 builder
    build_own.py             legacy own dataset builder
    wall_model.py            per-s CPU wall/damage proxy
    parkland_line.npz        platform finisher reference line
    wall_limits_all.npz      learned damage limits
    throttle_mlp2.npz        general throttle
    throttle_start_mlp.npz   start/low-speed throttle
    bc_model_v2.npz          brake/steer heads
    four_lap_compare.py      CPU 4-lap harness (reference only)
    rollout_compare.py       CPU 5 s A/B (reference only)
```

## CPU results already observed (not platform results)

- BC start throttle MAE on 8fc start: **0.098–0.109** vs v8 **0.086**.
- 8fc 5 s: BC no damage after the parkland-guard fix.
- Full CPU 4-lap: v8/BC still exceed `n ≈ 8` at `s ≈ 61`; CPU model line
  disagrees with the platform finisher (`n ≈ 4.2`).
- Therefore CPU is **screening only**; GPU/platform validation is required.

## Tests

```bash
python -m unittest -v test_adapter.py test_bc_policy.py test_wall_model.py test_gpu_adapter.py test_gpu_runner_import.py test_gpu_runner_smoke.py
```

## Path note

The CPU helpers default to a Windows `GPUSIM_REF` path. Set:

```bash
export GPUSIM_REF=/path/to/gpusim/sim/ref
```

For the GPU runner, prefer `RaceSim` observations directly and only reuse
`BCPolicy` and `platform_features`.









