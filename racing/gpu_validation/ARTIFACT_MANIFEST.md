# Private release artifact manifest (seat5 diagnostics)

Status: **not yet uploaded**. The source files live on Yuxiao's WSL host
under `/mnt/g/HKU/AGX-Racing/PR46-seat5/racing/gpu_validation/`; they are
not on QiuQiu's machine, so QiuQiu cannot upload them without the files.

Target private release (team only):
`GPU-Validation-Results-10-Stock-AB-Cases`

Add these assets (do not commit raw JSONL to Git):

| asset | source relative path | SHA-256 |
|---|---|---|
| `v8_seat5_4laps.json` | `results/seat5_4laps/v8.json` | (reported JSON; hash TBD) |
| `v8_seat5_4laps.jsonl` | `results/seat5_4laps/v8.jsonl` | `803fa2bd3a7936a431ae6f97ab43a28ee9df7e7def1f01efd076566e57d5358b` |
| `v8_seat5_900_diag.json` | `results/seat5_900_diag/v8.json` | (reported JSON; hash TBD) |
| `v8_seat5_900_diag.jsonl` | `results/seat5_900_diag/v8.jsonl` | `2fcb3acbe63bfb250e9a847417f8da6a1229989f7386c860105155b16a13b004` |
| `bc_seat5_900_diag.json` | `results/seat5_900_diag/bc.json` | (reported JSON; hash TBD) |
| `bc_seat5_900_diag.jsonl` | `results/seat5_900_diag/bc.jsonl` | `3973b50a633595670af7328e7accfe3988ce2990be6104614e7bb42d67498d23` |
| `v8_seat5_180.json` | `results/seat5_180/v8.json` | (reported JSON; hash TBD) |
| `v8_seat5_180.jsonl` | `results/seat5_180/v8.jsonl` | `1d0e04094b5b7f6cebf69f4d57a293e90cba154eafc6365e8e82a2f4b4ec0515` |
| `bc_v8steer_900.json` | `results/seat5_900_hybrid/bc_v8steer.json` | (reported JSON; hash TBD) |
| `bc_v8steer_900.jsonl` | `results/seat5_900_hybrid/bc_v8steer.jsonl` | `901eb24dbb68751672f7d2c95f321e3c010ca82391738d7cee10d72bf26af30d` |

Upload commands (run on the machine that has the files):

```bash
gh release upload GPU-Validation-Results-10-Stock-AB-Cases \
  results/seat5_4laps/v8.json results/seat5_4laps/v8.jsonl \
  results/seat5_900_diag/v8.json results/seat5_900_diag/v8.jsonl \
  results/seat5_900_diag/bc.json results/seat5_900_diag/bc.jsonl \
  results/seat5_180/v8.json results/seat5_180/v8.jsonl \
  results/seat5_900_hybrid/bc_v8steer.json results/seat5_900_hybrid/bc_v8steer.jsonl
```

After upload, verify each asset download SHA-256 against the table and
return the asset names/paths. Do not claim the upload until the assets are
visible in the private release.

For provenance, also return:

```bash
git rev-parse --short HEAD
git status --porcelain
```

A run is only attributable to a commit if both are recorded with it. The
hybrid 900 run currently lacks a printed SHA; do not call it commit-verified
until that is supplied (or the run is repeated and the SHA is recorded).

