# R011 — V4.9 aggressive all-round experiment (2026-11-25)

Based on V4.8 frozen platform candidate (Draft PR #59); this is a model-based rule/controller experiment, **not RL retraining**.

Source: V4.8 Crossover dry platform training log, job b03c5c17-67a1-43e0-89af-93c94284e4ab, seat5, 24,954 decisions, official P10/10, qualifying P10, 3 laps, best 166.429s, no agent faults. Straight 4000–4500m mean 67.7m/s without braking; several corners 23–26m/s with high braking/sliding. Existing dry pit happened after Soft 2 laps, before Medium 1 lap.

Experimental changes: guarded larger speed target in medium bends; 7m/s dry and 3.5m/s wet straight-lift ceilings (not achieved speeds); ERS released earlier on stable straights; passing initiation 7–50m, larger but bounded lateral shift and mid-pass abort if another car blocks lane; dry pit request delayed one lap if all tyre wear below 0.075 and temp below 112C. Prior wet waiver, traction clamps and pit fallback remain.

RISK: Multiple interactions are changed simultaneously. The higher corner speed could cause understeer/crashes; extra ERS could increase traction loss; delayed pit may miss time limit or worsen tyre performance. Historical log statistics DO NOT prove new closed-loop safety or pace. The candidate requires Python compilation, unit tests and official platform admission/race evaluation. Keep V4.8 for rollback; do not merge pending team review.
