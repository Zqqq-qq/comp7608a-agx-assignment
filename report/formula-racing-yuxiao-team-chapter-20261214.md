# Formula Racing — Strategy, Iteration and Evidence

*COMP7608A AGX Assignment — Racing section for the combined Racing + Tactical FPS team report*  
*Team-review copy | 14 December 2026 | For integration with the Tactical FPS chapter*

## Problem and Agent Design

Formula Racing requires a Python controller to make repeated decisions from permitted observations about the car, track, weather, resources and nearby competitors. The agent returns steering, throttle and brake commands, as well as discrete settings for energy deployment, aerodynamic modes and pit/tyre decisions. The documented event includes a one-lap qualifying session and a nominal four-lap race across **Parkland, Highland and Crossover**. Correct operation requires more than a fast lap: unstable steering, wet-weather grip loss, traffic, tyre degradation, fuel decisions or invalid compound changes can prevent a valid race result. In dry conditions, a classified finisher must use two different dry compounds, while pit stops change tyres but do not refuel [R1].

Our Racing subgroup developed several **separate controller and experiment lines**, not one continuously retrained neural network. The team used a legal-observation rule-based foundation, studied simulation calibration and behaviour cloning, and subsequently introduced conservative and aggressive model-informed control variants. The recurring engineering pattern was to design a specific change, freeze its source and upload identity, test what could be tested locally, then distinguish those results from official AGX race evidence. Yuxiao Liu (`Yuxiao-Liu233`) concentrated on tyre/pit compliance, Racing performance and later controller experiments. The teammate `QiuQiu-xuan` led important early baseline, simulation calibration and track-recovery experiments. Both roles are described separately to preserve attribution [R2–R7].

### Control architecture

The documented controllers combined five functions. First, a reference-line tracker used lateral offset, heading error, yaw rate and road curvature to choose steering; later candidates could interpolate precomputed track-specific racing lines. Second, a forward speed planner used previewed curvature and available grip to limit target velocity, with anticipatory braking before corners. Third, feedback gates suppressed additional throttle or aggressive lateral movement when the car was slipping, near a wall, turning sharply or entering a pit. Fourth, traffic logic limited speed behind nearby cars, while some later versions introduced a bounded passing-lane state. Finally, tyre, fuel, ERS and pit state were handled explicitly to maintain both performance and race legality [R1, R5–R9].

The following relationships express the **physical design intuition**, not an assertion that every historical version used exactly the same formula or coefficients:

\[
v_{\mathrm{curve}}\;\approx\;\sqrt{\frac{a_{\mathrm{lat,max}}}{\max(|\kappa|,\varepsilon)}}\qquad
v_i^2\;\leq\;v_{i+1}^2+2a_{\mathrm{brake}}\Delta s.
\]

Here, the first relationship estimates the curvature-limited speed, and the second expresses the need to brake for a later speed constraint. Grip estimates change with road wetness and tyres; road width, vehicle stability, opponent separation and the competition rules impose further practical limits. A numerical speed limit alone is insufficient unless it is consistent with the steering and braking controller.

### Tyre, pit and overtaking decisions

A substantial early part of Yuxiao's work focused on ensuring that the driver selected valid compounds and actually requested a stop at an appropriate race phase. This mattered because a nominally fast strategy could be invalid if it failed a dry-compound requirement. Later refinements considered tyre wear and temperature alongside the remaining race distance; these were **candidate decisions**, not verified improvements in pit time [R4, R9].

The wet-weather race evidence subsequently revealed another bottleneck. In one V4.5 Highland extremely wet recording, **14,490 of 23,237 race decisions (62.4%)** were affected by a front-car target-speed cap, and **7,260 (31.2%)** indicated front- or rear-wheel slip. Simply increasing throttle would have ignored collision and traction risk. V4.6 instead proposed a guarded passing-lane state: select a passing direction only when the road was sufficiently straight and wide, blend the lateral target gradually, and release some following restrictions only after **observed physical separation**, rather than assuming the proposed line was already clear. The experimental lateral shift was bounded to about **2.55 m**, with immediate cancellation on slip, unsafe yaw, narrow road, pit entry or a second obstacle [R6].

## Development History: Hypotheses, Changes, and Failures

### Official starter and early Racing-team development

The official starter is a meaningful reference, but it must not be credited to an individual developer as a newly invented algorithm. An unmodified platform starter was used in the first documented R001 Parkland match: the agent qualified **P2** and completed four race laps **P2/10 in 435.05 s**, 3.61 s behind the winner. Conditions became wetter, and a single result cannot establish a causal improvement over other agents [R2].

The early Racing-team experiments led by Qiu exposed important problems with simulator fidelity and track boundaries. An approximate CPU/GPU physics surrogate could reproduce some Highland failure locations closely, yet retained substantial position error on Parkland. In a documented Crossover failure, an early version stopped with damage around longitudinal position **s = 5,421.3 m** and lateral offset **n = 4.53 m**. Its subsequent protection changes moved lateral intervention earlier. Other tests considered cross-track vehicle setup using historical public results; an aggressive low-fuel variant was associated with multiple qualifying-stage DNFs, motivating a more conservative setup and wider Highland/Crossover recovery guards. These are **teammate-led work**, and passing local tests or AGX admission did not automatically demonstrate successful four-lap races [R3].

### Learning-based steering: why low offline error was not enough

Yuxiao also explored a distinct **V8–V10 local development line**. The surviving older-chat reconstruction describes a rule-based V8 reference controller, supervised imitation of its steering, and a hybrid fallback strategy. These results are important to the team's reasoning process, but their original training scripts, data split records, fitted models and all simulator traces **have not been independently re-audited for this report**. Accordingly, the numerical model metrics below are explicitly *historical development records*, not final verified AGX competition results.

| Historical experiment | Technical change | Archived local result | Interpretation |
| --- | --- | --- | --- |
| **V8** | Rule-based preview steering with track/wet safety guards | Reported completed local wet Parkland four-lap cases; other circuits exposed failures | A useful simulator reference, not a universally robust policy. |
| **V9 Ridge** | About **43 input features**, **13,057** local V8-derived decisions, Ridge steering imitation (reported \(\lambda=10\)) | Offline **MAE 0.009036**, **RMSE 0.020143**; early closed-loop track departure | Accurate one-step imitation did not preserve long-horizon stability. |
| **V9.1 Extra Trees** | Nonlinear steering imitation using **32 trees** | Offline **MAE 0.004803**, **RMSE 0.012953**; closed-loop departure after approximately **26 s** | Lower MAE did not guarantee safe new trajectories. |
| **V10 hybrid** | Retain rule-based control and test small output modifications | Four reported local Parkland four-lap trials completed; near-zero net time improvement; package compatibility errors also observed | Stability was more valuable than a negligible simulated speed gain. |

The failure mechanism is conceptually important: when a learner makes a slightly different steering decision from its demonstration policy, it changes its **next observation**. These off-demonstration states compound over time, so low one-step mean absolute error cannot by itself establish a stable feedback controller. The team therefore continued to favour rule/physics safety constraints and closed-loop evidence over a metric that looked favourable only on logged observations. No original source examined for this report establishes that a Racing PPO or end-to-end deep-RL policy was successfully trained and used in the course competition.

A further **V11 preview** was not the same agent as Qiu's platform v8 or the V4.x branch. Its recorded ZIP was an intentionally lightweight **non-RL** model-informed controller. Two source-hash-matched official exports give **Highland P1/10 (three laps; absolute time limit)** and **Parkland P5/10 (three laps)**. Therefore the Highland result is *platform-classified first*, **not** a completed four-lap victory. This distinction is central to accurate reporting [R4].

### Yuxiao's stable personal V4 and the V4.5–V4.9 improvement chain

The personally archived platform **V4** (internally described as a V3.1 dry pit/compound fix) is different from Qiu's earlier experiment also named “v4”. A frozen ZIP and source hash connect it to two actual Highland official recordings. The **dry** race completed four laps, changed tyres once, incurred **zero action faults**, and finished **P2/10**, with a fastest lap of **178.736 s**. The **wet** race was also classified **P2/10** with zero action faults, but ended after three laps at the absolute time limit; its best lap was **219.789 s**. These races validate the existence of one working pit-compliant reference, not its superiority on all three tracks [R5].

The next sequence tested the hypothesis that a stable but cautious driver could gain speed without sacrificing its existing safeguards. The PR source at the time of creation sometimes described candidates as *not yet uploaded*; later source-hash-matched platform recordings must be considered separately rather than changing the historical PR status retroactively.

| Version / evidence | Problem addressed and bounded intervention | Validation and limitation |
| --- | --- | --- |
| **V4.5 / R007** | Improve moderate-corner pace and distant following: target speed **≤ +1.25 m/s**, throttle **≤ +0.12**, brake release **≤ 0.055** versus V4.4. | **9/9 unit tests**, 70,631 old decisions replayed; **386** changed longitudinal outputs (0.55%). A later true extremely wet Highland race was **P4/10 after two laps, unclassified** at time limit. [R6] |
| **V4.6 / R008** | Reduce the wet traffic bottleneck through a bounded, stability-gated passing-lane state, rather than merely adding throttle. | **9/9 tests**; 29,918 historical V4.5 actions reconstructed; 3,972 bounded counterfactual steering changes. A later AGX match recorded **P4/10, three laps, 210.873 s best**; no controlled A/B isolates passing effectiveness. [R6–R7] |
| **V4.7 / R009** | Improve **unobstructed** base pace with a conditional additional corner target **≤ +1.8 m/s**, throttle **≤ +0.10** and brake release **≤ 0.035**. | **8/8 tests** and 47,914 historical observations; no independently confirmed new official V4.7 race in the reviewed PR. [R7] |
| **V4.8 / R010** | Add guarded straight-line acceleration based on ~**180 m** preview, and allow earlier but bounded passing attempts. | **8/8 tests**, 72,960 old decisions audited. Subsequent platform evidence includes an actual **P10/10** result after three laps: more aggressive target speeds did not guarantee competitive placement. [R8] |
| **V4.9 / R011** | Coordinate faster corners, straight/ERS use, passing triggers and tyre/temperature-dependent pit timing. | **7/7 CI tests**, ZIP/source identity passed. The reviewed PR does **not** establish AGX admission or an official closed-loop race for this exact ZIP. [R9] |

This chain illustrates a useful distinction between **code verification** and **competition performance**. For example, 70,631 successful historical-action comparisons can show that a controller behaves deterministically and modifies only intended cases, but cannot prove a quicker new lap. Conversely, an authentic official P10 result is valid evidence of a bad race, even when the candidate passes all unit tests. The experiments encouraged the team to retain rollback candidates, track source hashes, evaluate weather/traffic conditions explicitly, and resist the assumption that a more aggressive target speed is always better.

### Later R030–R034: externally sourced line planning and attribution

After the V4.x line, Yuxiao provided an **externally sourced** high-ranking-style racing-line controller, retrospectively labelled **R030**, as a comparative starting point for further AI-assisted changes. **The original author, precise provenance and reuse permission are not yet established. The team's original contribution cannot include claiming the supplied path planner was invented in-house.** The reviewable contribution is instead baseline selection, fault detection, modification instructions, validation, log interpretation and subsequent prototype tests.

The older development account describes an original R030 wet-grip expression that could become negative near maximum wetness, leading to a square-root domain error; a low-speed recovery counter that reset each action; and following limits relaxed using a *planned* lane offset instead of measured separation. A corrected **R030 Fixed** ZIP restored a seven-array path archive with an approximately **9 kg** fuel setting. The retrospective source maps the Fixed ZIP to an actual **Parkland P9/10, two-lap unclassified** recording, but the complete original ZIP and game export still require renewed independent inspection [R10].

Subsequent changes were organized into distinct candidates, **not** one necessarily linear or officially deployed source tree:

| Version | Design response | Reportable status |
| --- | --- | --- |
| **R031/R032** | Stabilize extreme-wet calculations; preserve low-speed state; use actual lateral clearance; align with the Fixed archive structure. | Old-state replay and unit tests in the retrospective record; **no proven race improvement**. |
| **R033 Champion Pace** | Use public Highland winner behaviour as an offline pace reference; challenge conservative speed caps. | Historical **Parkland dry qualifying P1, wet race P8/10 after two laps**, unclassified. Original recording and ZIP need independent recheck. |
| **R034 All Circuits** | Respond to Yuxiao's insistence that any optimization must address the **randomly selected three tracks**, replacing single-offset rules with real road-width and stability conditions. | History-replay action changes, **not** an actual new race time. |
| **R034 Wet Fusion Upgrade** | Separate candidate with an `UpgradedDriver`, wet-line blending, tyre-grip estimation and speed-envelope/energy management. | Historical tests reported; **AGX upload/activation and official results not verified**. |

The historical R033 diagnostic is particularly instructive: strong dry qualifying was followed by poor wet-race pace. The recovered narrative reports a guard that forced some targets toward **18 m/s** when lateral offset exceeded a fixed threshold, potentially mistaking a legitimate racing-line offset for a safety violation. This is a **plausible software explanation**, not a proven single-cause attribution without the original action/observation logs. The responsible conclusion is that both **safety over-constraint** and **unsafe aggression** can harm performance, and neither should be assessed from isolated qualifying performance alone.

## Selected Official Platform Evidence

The following results are from recorded platform exports corroborated in the named PRs. **“Position” is the platform's reported position, not the course-wide final ranking.** A race with only two or three laps can still show a platform classification or settlement, but that must not be called a completed four-lap race.

| Frozen source / event | Track | Platform position | Recorded race laps | Main evidence and caveat |
| --- | --- | --- | --- | --- |
| **R001 official starter** | Parkland | **P2/10** | **4** | 435.05 s; unmodified provided strategy; [R2]. |
| **Yuxiao V4 dry** | Highland | **P2/10** | **4** | 178.736 s best lap; one pit; zero action faults; [R5]. |
| **Yuxiao V4 wet** | Highland | **P2/10** | **3** | 219.789 s best; absolute time limit; not four-lap complete; [R5]. |
| **Yuxiao V11** | Highland | **P1/10** | **3** | 223.698 s best; `running` at absolute time limit; [R4]. |
| **Yuxiao V11** | Parkland | **P5/10** | **3** | 177.405 s best; `finished`, one lap behind winner; [R4]. |
| **Yuxiao V4.5** | Highland | **P4/10** | **2** | Extremely wet; `unclassified`; best 249.358 s; [R6]. |
| **Yuxiao V4.6** | Extreme-wet match | **P4/10** | **3** | 210.873 s best; time-limited; [R7]. |
| **Yuxiao V4.8** | Archived match | **P10/10** | **3** | 166.429 s best; version-matched PR evidence; [R9]. |

Additional R030 Fixed and R033 race figures are **not in this verified table**, because they currently derive from the earlier-chat retrospective rather than freshly reviewed raw source packages and export metadata [R10]. Likewise, the grading-account leaderboard result and the identity of the final activated Racing ZIP remain **[VERIFY BEFORE SUBMISSION]**. They should be inserted into the shared report's final AGX competition-result section, after comparing the official account, version ID, source hash and settled match data.

## AI Assistance, Human Decisions, and Evaluation Integrity

The coursework explicitly rewards the quality of iterative experimentation and documented AI use, rather than an unsupported claim that AI automatically produced a winning driver. The Racing work contains specific **human problem → AI-assisted proposal → test/evidence → human decision** cycles. The following examples are appropriate for the team report:

1. **Preventing a false machine-learning success claim.** AI-assisted implementation and tuning enabled the historical Ridge and Extra Trees experiments. Yuxiao rejected single-step error as sufficient evidence after the reported closed-loop failures and kept rule-based stability and full-lap behaviour as decision criteria. Training metrics remain historical until the underlying artifacts are recovered.
2. **Fixing platform deployment rather than just tuning algorithms.** On an archived V10 branch, ZIP member-layout and NPZ tensor-type validation errors motivated packaging and array-content checks. A syntactically valid Python script did not automatically imply a platform-admitted submission.
3. **Turning V4.5 failure diagnosis into a specific hypothesis.** After evaluating the true extreme-wet P4 recording and its high fraction of traffic-capped decisions, Yuxiao requested more active overtaking. AI-assisted changes generated a bounded passing state and regression tests; subsequent match results were recorded without claiming a randomized causal test.
4. **Keeping counterfactual replay claims narrow.** Automated scripts recreated old controller actions and compared candidate commands on fixed historical observations. The team did not equate the number of changed steering commands with actual overtakes, collision-free laps or improved rankings.
5. **Correcting the optimization target.** Following a public Highland winner analysis, Yuxiao pointed out that course races can select Parkland, Highland or Crossover, so a Highland-only pace optimization could be misleading. The later R034 experiments widened the target to physical width and wet-weather constraints on all three tracks, without inventing new official outcomes.
6. **Respecting external-code provenance.** Yuxiao supplied an outside R030 candidate for investigation. Its original racing-line method is not a team-created invention. AI-assisted debugging and subsequent changes should be credited separately from the third-party original; the source/permission question remains open.

Across these examples, ChatGPT/Codex assistance included technical explanation, proposing controller edits, code generation, unit tests, log analysis and packaging checks. Human contributions included supplying real AGX exports and candidate ZIPs, setting risk and performance priorities, requesting experiments, rejecting overconfident interpretations and deciding which candidate to preserve. The evidence presently supports **rule-based/model-informed driving with limited supervised imitation studies**, **not** a successfully trained or deployed Racing PPO agent [R5–R10].

## Racing Contributions, Limitations and Handoff

**Division of work.** The original starter and early Racing experiments R001–R006 were largely archived or led by `QiuQiu-xuan` and other identified team participants. Yuxiao's attributable work includes the V4 tyre/pit compliance fix with verified Highland outcomes, the V11 platform archive, the V4.5–V4.9 speed, passing and energy/pit strategy line, the historical local imitation-learning experiments, examination of externally supplied R030 and subsequent prototype directions, and evidence/report integration. The complete final team report should contain one consolidated all-member contribution table verified by each owner, rather than separate and possibly conflicting lists in the Racing and FPS chapters [R2–R10].

**Limitations.** Platform matches were not balanced A/B tests with fixed weather, opponent set and race seeds. Simulator physics and quick checks cannot replace official full-race evaluation. Counterfactual replay does not execute the new trajectory. For V8–V10 and R030–R034, numerical details are partly preserved only through the earlier-chat retrospective; source files and some platform logs are not yet available for independent verification. The externally supplied R030 author's attribution and reuse permission require checking. The final course grading account, enabled Racing build, date of last official rated match and class-wide rank have not been confirmed. None of these limitations should be concealed by copying historical screenshots or by treating a candidate's newest commit as its platform version.

**Takeaway.** The Racing contribution demonstrates an evidence-driven shift from basic legal control and dry-pit correctness toward physics-aware planning, stronger wet/traffic safeguards, measured speed experiments and critical use of AI assistance. Some genuine platform results were competitive, while other seemingly promising proposals failed or remained unverified. The most generalizable result is a reliable development process that prioritizes **traceable versions, real match outcomes, closed-loop behaviour and honest attribution** over unsupported claims of algorithmic improvement.

## Racing Evidence References (to merge into the report-wide bibliography)

- **[R1]** HKU, *COMP7608A AGX Assignment Instructions*, 12 November 2026, pp. 2–8 and 20–25 (course handout).
- **[R2]** Team AGX repository, [R001 official starter result, PR #12](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/12).
- **[R3]** Qiu's early Racing team experiments and repairs, [PR #28](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/28), [PR #31](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/31), [PR #35](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/35) and [PR #41](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/41).
- **[R4]** Yuxiao's source-matched V11 Highland/Parkland recordings, [PR #51](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/51).
- **[R5]** Yuxiao's platform V4, verified dry/wet Highland matches and pit-rule checks, [PR #54](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/54).
- **[R6]** V4.5 and V4.6 traces, safety decisions, tests and platform follow-up, [PR #56](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/56) and [PR #57](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/57).
- **[R7]** V4.7 and actual V4.6 source-hash-matched follow-up, [PR #58](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/58) and [PR #59](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/59).
- **[R8]** V4.8 controller/archived replay evidence, [PR #59](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/59).
- **[R9]** V4.8 official trace and V4.9 unverified candidate, [PR #60](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/60).
- **[R10]** Yuxiao's *14 December 2026 retrospective Racing development archive* (private prior-chat reconstruction; original V8–V10 training artifacts and R030–R034 source/log files not independently re-audited). Keep as **provisional secondary evidence**, not a replacement for original logs or accepted competition versions.
