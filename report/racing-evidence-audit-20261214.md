# Formula Racing source audit — 14 December 2026

**Purpose:** distinguish the retrospective Racing-chat summary supplied to the report editor from independently corroborated PRs. The private conversation text and large raw `training.jsonl` archives are not copied into this shared repository. This is an internal reviewer checklist, not a claim of Moodle compliance.

| Evidence / claim | Current ground truth available to the report editor | Publication status |
| --- | --- | --- |
| R001 official starter, Parkland P2, 435.05s | [PR #12](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/12) official result and job `eb95a1bc-9a21-4b9e-8c18-2e3ecb10621b` | Good to include as a **starter** baseline; not authored by Yuxiao. |
| Personal platform V4, two Highland P2 | [PR #54](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/54): dry four-lap complete, wet three laps time limit | Include with weather/lap outcome distinction. |
| Personal V11 Highland P1, Parkland P5 | [PR #51](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/51), common ZIP SHA, source metadata, two job IDs | Include with **Highland 3-lap absolute-time-limit** qualification. |
| R003–R006, Qiu's early baselines/failed setup & recovery | PRs #29, #31, #35, #41 | Team evidence, **Qiu-authored**. Never label as Yuxiao personal experiments. |
| R007–R011 / V4.5–V4.9 | Yuxiao PRs #56–#60, reproducibility tests, archived selected official races | Separate offline tests from actual platform games; no verified V4.9 closed-loop result in reviewed PR. |
| V8–V10 rule-based/ML experiments; V9 Ridge 0.009036 MAE; V9.1 Extra Trees 0.004803 MAE | Retrospective extract from Yuxiao's prior development conversation, supplied 14 Dec. Original `steering_v9_ridge.npz`, tree model, split manifest, simulation logs not retrieved in this turn. | **PROVISIONAL** historical experiment description only, not newly audited or officially deployed. |
| R030 Fixed P9 wet race, `749c322d-c08f-42f2-89ac-740a5f445b98`, ZIP SHA `1150a31e…` | Retrospective extract says it cross-checked source_hash vs ZIP. Neither raw log nor original package is present in current report PR. | **PROVISIONAL** pending original ZIP/job metadata cross-check. |
| R033 dry qualifying P1, wet race P8, 18m/s cap, job `54728f5a-5dbe-4da0-80c8-fed878577f5c` | Retrospective extract with detailed metadata/code diagnosis. Original R033 matching package not independently fetched. | **PROVISIONAL** and interpret as observation, not proven single-cause performance gain/failure. |
| R034 all-circuits / R034 Wet Fusion Upgrade | Retrospective extract: two distinct code structures, offline tests, no verified upload | **DO NOT** claim admission, deployment or AGX result. |
| External high-ranking R030 original | Provided by user in previous development discussion; origin and licensing not confirmed | **HIGH PRIORITY ACADEMIC INTEGRITY**: attribute to original creator/source if available; describe adaptation and testing only; do not claim baseline was original team algorithm. |
| Latest registered **grading account**, both-game activated versions, class rank | Current team records still do not identify the official course account and final result | **BLOCKER for final ranking subsection**, not a blocker for evidence-based draft. |

## Concrete next evidence requests (do not share passwords)

1. Racing registered grading account and final activated version ID, with metadata and final result; FPS group separately confirms the same for FPS.
2. If accessible, the **three original platform exports** from older chat: `training-c463069b-0e81-4061-9dd0-b73efee4ccb0(1).jsonl`, `training-749c322d-c08f-42f2-89ac-740a5f445b98.jsonl`, `training-54728f5a-5dbe-4da0-80c8-fed878577f5c.jsonl`, and their corresponding frozen ZIPs. Their job IDs in the retrospective extract are the basis of provisional results, not independently replayed in this report branch.
3. V8–V10 original simulator summary logs, `steering_v9_ridge.npz`, Extra Trees model, training/evaluation split, and validation scripts. These are needed before placing precision metrics in a formally reproduced evaluation table.
4. Credit/source/licence or permission information for the externally sourced R030 line.
5. Each member's contribution and AI use confirmation; clearly distinguish the originating developer, AI-assisted code changes, evaluator, and source-data provider.

## Report style guardrails

- Preserve the three distinct names: Qiu platform v8, Yuxiao historical local V8/V9–V11, and externally supplied R030–R034. `python-agent-v8.zip` in one archived case actually identified a V4.8 bundle by SHA, not the ML-era V8.
- Treat official placement/classification and four-lap completion separately: e.g. a P1 under absolute time limit is **not** a four-lap win.
- Action replay on old states is **not closed-loop** driving, and local simulation is **not official AGX**.
- Do not imply all Racing machine learning ideas (e.g. PPO, neural RL) were trained or deployed. The source supports limited supervised steering imitation experiments with historical metrics.
