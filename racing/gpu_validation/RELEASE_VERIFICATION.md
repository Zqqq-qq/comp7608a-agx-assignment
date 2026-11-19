# Private release verification (2026-11-19)

## Existing asset

Downloaded:
`GPU-Validation-Results-10-Stock-AB-Cases/agx_stock_gpu_validation_logs.tar.gz`

| field | value |
|---|---|
| size | 294,581 B |
| SHA-256 | `FAA3430B612E257A4AAA124592D379F0FA44ACFC299AE63FA278D83DBA45EF2E` |

This matches the previously reported original 10-case archive. It is **not**
the seat5 4-lap/180s/900/hybrid set.

## Missing assets

The following are still absent from the release, so their SHAs/provenance
cannot be independently verified:

- `results/seat5_4laps/v8.{json,jsonl}`
- `results/seat5_900_diag/{v8,bc}.{json,jsonl}`
- `results/seat5_180/v8.{json,jsonl}`
- `results/seat5_900_hybrid/bc_v8steer.{json,jsonl}`

Reported hashes (not yet verified):

- 4lap v8 `803fa2bd3a7936a431ae6f97ab43a28ee9df7e7def1f01efd076566e57d5358b`
- 900 v8 `2fcb3acbe63bfb250e9a847417f8da6a1229989f7386c860105155b16a13b004`
- 900 bc `3973b50a633595670af7328e7accfe3988ce2990be6104614e7bb42d67498d23`
- 180 v8 `1d0e04094b5b7f6cebf69f4d57a293e90cba154eafc6365e8e82a2f4b4ec0515`
- hybrid 900 `901eb24dbb68751672f7d2c95f321e3c010ca82391738d7cee10d72bf26af30d`

## Provenance

No `git rev-parse --short HEAD` / `git status --porcelain` was provided with
the 4-lap, 180s, 900, or hybrid runs. The hybrid run explicitly says the
checkout SHA was not printed. Therefore none of these reported results is
commit-verified yet.

## Decision

- Do not write "independently verified" for these results.
- Do not upload v8 to the platform based on them.
- Upload the assets and report HEAD/status, then re-run this check.
