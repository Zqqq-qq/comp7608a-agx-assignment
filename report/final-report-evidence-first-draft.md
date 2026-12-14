# COMP7608A AGX Assignment: Design, Iteration, and Evaluation of Formula Racing and Tactical FPS Agents

**TEAM REPORT — EVIDENCE-BASED WORKING DRAFT**  
**Prepared for internal review:** 14 December 2026  
**Submission status:** NOT SUBMITTED. The assignment-specific author list, final grading account, current competition version and ranking, exact Moodle submission rules, and all-member sign-off require confirmation.

> **Scope and provenance.** This draft combines Formula Racing and Tactical FPS work documented in the team's [AGX repository](https://github.com/Zqqq-qq/comp7608a-agx-assignment), including its main branch and named experimental PR branches. Several original logs and candidate implementations reside only in PR branches or local evidence archives. The latest documented Racing PR in the reviewed sources dates to 24 November; this is **not** proof that no subsequent platform activity occurred. Please obtain final platform evidence directly from the respective account owners before freezing the submitted report. This document must not be treated as a verified final competition leaderboard.

## Abstract

We developed and evaluated agent strategies for the COMP7608A AGX Assignment across two different interactive game environments: Formula Racing and Tactical FPS. The Racing work focused on vehicle setup, safe steering and speed control, tyre and pit-stop rules, slip-aware acceleration, and traffic-aware overtaking. The FPS work focused on navigation, enemy engagement, weapon timing, bomb objectives, and situational awareness. Rather than presenting one final agent without context, we document the design–test–diagnose–revise cycle and the role of AI assistance.

Evidence ranges from official competition logs to source-code tests, matched local FPSLab comparisons, and counterfactual action replay on historical Racing observations. An early Racing version achieved second place in two documented Highland matches, although only the dry match completed all four racing laps; later aggressive variants exposed the trade-off between theoretical pace and verified reliability. In FPS, the documented v3 strategy lost four official matches, while v3.1 recorded five wins in nine subsequent official matches under non-identical opponents and conditions. A controlled, but approximate, 80-match local ablation investigated sound and scanning options. These observations must not be interpreted as controlled proof of an improvement in official ranking.

The main contribution is a documented engineering and evaluation process that distinguishes successful deployment, offline correctness, actual match performance, and untested future hypotheses. The final registered-account results and final leaderboard positions remain to be inserted from AGX's current official records.

## 1. Assignment Objectives and Evidence Policy

According to the team's preserved summary of the official Assignment Instructions, the report component contributes **80 out of 100 marks**: strategy design and implementation (20), iterations and AI usage (40), results and reflection (10), and teamwork (10). The remaining **20 marks** derive from the two competition rankings, Racing and FPS, subject to the course's ranking formula. Racing and FPS are separate competitions within the same assignment. [Course requirements summary](../README.md) · [Rules notes](../docs/rules.md).

The recorded official competition window ends on **15 December 2026 at 23:59:59 China Standard Time (UTC+8)**. The student's Moodle course-list screenshot previously indicated **Assignment_Final_Report, 18 December 2026 at 23:59 in Moodle's displayed timezone**; the exact association of this entry with the AGX deliverable, its submission mechanism, and any specific format rules must still be confirmed at the assignment page. Do not equate the competition cutoff with the report cutoff.

This report uses three distinct evidence tiers:

1. **Official platform evidence:** actual submission/admission/activation records, metadata-bound game logs, official scores, classification and leaderboard snapshots. These can support statements about what happened in a particular real match, but unrelated matches cannot establish causality.
2. **Local evaluation and static checks:** reproducible source tests, local FPSLab games, candidate bundle checksums, and code reviews. These can validate behaviour in the tested setting, not necessarily production performance.
3. **Historical-observation replay:** running a new controller against observations recorded by an older controller. This can reveal changed actions and violations of stated invariants but is **not closed-loop simulation**. It cannot prove a new driving trajectory is faster or safer.

Where final account, match IDs, timestamps, source hashes, or final ranking are missing, we use **[VERIFY]** rather than guessing.

## 2. System and Strategy Design (20 marks)

### 2.1 Formula Racing: observation-based vehicle and driving control

Racing requires an agent to select a valid vehicle design and issue legal driving actions under changing track, weather, wear, traffic and energy conditions. The three documented tracks are **Parkland, Highland and Crossover**. A competitive race involves a qualifying lap and a four-lap race; the team must respect the event's tyre, pit-stop and fuel rules. On a dry race, two dry tyre compounds must be used; pit stops change tyres without refuelling. [Recorded racing rules](../docs/rules.md).

The team's Racing approach is a **hand-engineered, model-informed state controller**, not a newly trained reinforcement-learning policy. Its functional elements include: (i) road-centred steering with lateral-error feedback and track-specific recovery guards, (ii) curvature-aware target speed and gradual brake/throttle control, (iii) weather and slip gates, (iv) traffic-following caps and, in later candidates, a bounded overtaking lane offset, (v) controlled use of ERS, and (vi) tyre wear/temperature monitoring with dry-compound and pit-stop safeguards.

The implementation maintains explicit protections: risky additional speed or lateral movement is gated on road width, stable yaw/heading, small offset, acceptable slip, and no nearby conflicting car. The experimental branches keep source and vehicle design identities frozen in standalone upload bundles, normally with root-level \`agent.py\` and \`design.json\`. The registered competition version, however, must be confirmed independently of any Git branch. [Racing v4 platform evidence](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/54) · [v4.9 candidate design](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/60).

### 2.2 Tactical FPS: legal observations, tactical state and objective actions

The FPS environment is a team-based 5v5 bomb mode. The team's agents operate under the legal per-player observation rather than receiving global hidden positions from the spectator replay. Core control decisions include navigation and stuck recovery, engagement and aim/fire timing, purchasing and weapons, planting or defusing the bomb, and reacting to visible enemies or permitted sound observations. The team split the FPS effort among three members and the Racing effort among two members, while retaining collective oversight. [Team contribution record](../docs/contributions.md).

A key engineering lesson was that correct isolated commands are insufficient if action priorities conflict. In the FPS v3.1 repair, braking was adjusted so that it no longer inadvertently prevented firing; agents were prevented from remaining stationary at long range; bomb plant/defuse progress was preserved across subsequent actions; and the stuck/movement thresholds were revised. Later designs addressed mistargeting a bomb site, engagement posture and zone coverage. These mechanisms were checked in code and selected tests; specific official-match gains are reported separately. [F002 record](../experiments/F002.md) · [FPS v3.3 changes](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/50).

Different member candidates were retained as separate lines of work. For example, Jun's candidate provided configurable sound and scanning features and ran an 80-match FPSLab ablation; How's Nevaio release dynamically redistributed defence based on legal teammate zone counts. Neither local candidate's isolated tests should be mistaken for a controlled full AGX leaderboard gain. [Jun F005](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/37) · [How zone coverage](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/53).

## 3. Experimental Iterations and AI-Assisted Development (40 marks)

### 3.1 Racing: failure-driven correction and subsequent performance exploration

The Racing evidence documents two distinct stages: recovery from observed failure and experimental speed optimization. Both successful and unsuccessful iterations are important to understanding our design choices.

| Iteration | Evidence-based design decision | Actual evidence | Interpretation/status |
| --- | --- | --- | --- |
| R003–R004 (Qiu) | Added track-specific Crossover lateral correction and dry pit safeguards. | Official v4 Crossover qualifying failure: at longitudinal position s≈5421.3, lateral offset n≈4.53 with damage and zero velocity; v5 was uploaded/admitted after a correction. | The failure and code correction are real. Admission alone **does not prove** a repaired full race. [PR #31](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/31). |
| R005–R006 (Qiu) | Explored cross-track setup, then expanded Crossover/Highland protection and restored a more conservative design. | One v6 setup was selected from 58 historical games / 223 finishers; four documented v6 DNF cases occurred in qualifying/lap 0. A v7 revision passed admission. | Historical selection and local CPU checks have limitations, and the v7 result must be evaluated separately. [PR #35](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/35) · [PR #41](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/41). |
| Yuxiao's verified platform V4 (internal V3.1) | Repaired dry pit/tyre changes while maintaining conservative control. | Highland dry official P2/10, four laps completed, one pit stop and zero agent faults, fastest lap 178.736s. Highland wet official P2/10, three laps before absolute time cap, zero faults and best lap 219.789s. | The two official records support those particular outcomes; wet P2 **was not a four-lap finish**. No matched A/B against all rivals. [PR #54](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/54). |
| R007 / V4.5 (Yuxiao) | Raised mid-corner speed only when stable; cautiously loosened distant traffic restriction. | 70,631 historical V4.4 decisions replayed exactly; V4.5 changed 386 longitudinal decisions (0.55%). A later actual V4.5 Highland extremely wet match recorded P4/10 after only two laps before the time cap, with no agent fault. | Initial replay was open-loop; the subsequent platform observation is a real V4.5 run but not a complete four-lap finish. [R007](https://github.com/Zqqq-qq/comp7608a-agx-assignment/blob/racing/v45-alltrack-safe-pace-yuxiao/experiments/R007-v45-platform-pilot.md) · [PR #57 V4.5 log](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/57). |
| R008 / V4.6 (Yuxiao) | Introduced bounded, slip-aware overtaking lane selection under wide-road and stable-body conditions. | Actual very-wet V4.6 log recorded qualifying P8/10, race P4/10 after three laps at the time cap, fastest 210.873s; replay of 25,046 decisions matched the frozen controller. | Platform outcome observed; the effect of the overtaking change cannot be isolated without matched conditions. [PR #59](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/59). |
| R009–R011 / V4.7–V4.9 (Yuxiao) | Progressively examined corner pace, brake release, stable straight-line acceleration, more aggressive traffic passing, ERS and pit timing. | Offline replay and automated unit tests passed. The V4.9 PR reports 7/7 unit tests and a two-file ZIP integrity check. It uses a V4.8 log showing official P10/10 and three laps, but the **V4.9 policy itself has no recorded official validation** in the reviewed PR. | Candidate engineering is documented, but new speed/safety/ranking improvement is **not verified**. [PR #58](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/58) · [#59](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/59) · [#60](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/60). |

The clearest lesson is that maximizing instantaneous speed is not equivalent to achieving a valid racing classification. Very wet conditions, traction limits, traffic, pit constraints and absolute time limits interact. Later candidates explicitly sought more pace, but combining several changes makes attribution difficult. Accordingly, verified older race outcomes and newer unverified engineering candidates should be reported separately.

### 3.2 FPS: official regression, objective repair, and local ablations

An official FPS baseline built from the example v2 agent recorded two valid early games: a **3:13 loss** on Nevaio and **13:2 win** on Mirage. Earlier v1 matches were marked voided by the platform and were not valid scoring evidence. The two v2 matches, involving different opponents/maps, cannot quantify the causal value of the new baseline. [F001](../experiments/F001.md).

The v3 revision changed multiple navigation/combat/objective behaviours simultaneously and then recorded **four official defeats in four games**. Code review identified several objective and shooting conflicts. The repaired v3.1 went **five wins / four losses** across nine later official matches; within the recorded rated six-game window it went four wins/two losses, with rating 1000→1174.56. These are **uncontrolled sequential observations**, not a seeded paired experiment. The same evidence shows how misleading team wins alone can be: across two exported player-level logs, a nonempty visible-enemy list occurred in just **0.74% and 0.96%** of live/alive decisions, and the closest visible enemy was **23.07m and 28.40m** respectively. This motivated testing engagement and awareness without claiming they were the sole cause of poor combat. [F002](../experiments/F002.md).

Jun's **F005** local experiment controlled sound and scanning switches under a 5-map × 2-seed × swapped-side design, producing **80 FPSLab quick matches**, 20 per configuration, all zero agent faults. The archive records:

| Sound / scanning configuration | Win / draw / loss | Round score | Total damage | Kills / deaths |
| --- | ---: | ---: | ---: | ---: |
| Both off | 6 / 13 / 1 | 45:32 | 14,307.220 | 126 / 17 |
| Sound only | 10 / 8 / 2 | 48:30 | 15,179.356 | 139 / 16 |
| Scanning only | 8 / 10 / 2 | 46:31 | 16,497.769 | 150 / 8 |
| Both on | 7 / 11 / 2 | 45:31 | 15,465.752 | 140 / 12 |

Sound-only recorded the most wins; scanning-only the most damage and fewest deaths. The combined setting did not consistently outperform the best single change. The experiment used a **quick, approximate FPSLab clock**, not official AGX matches. Eight of 20 matches per configuration had no visible enemies, so generalization to actual combat is uncertain. The candidate did not become an official platform result in the reviewed PR. [F005 source](https://github.com/Zqqq-qq/comp7608a-agx-assignment/blob/fps/jun040504-v01/experiments/F005.md).

Zqqq's FPS **V3.3/F008** iteration used six available individual action logs from a ten-match collection and diagnosed bomb-site routing and movement/fire conflicts. Its open-loop replay covered **218,223 logged observations** and five controller configurations; the candidate reduced simultaneous move-plus-fire requests from **742 to 216**, retained the previously counted fire/plant/defuse requests, and changed 32 incorrect bomb-zone callback actions to braking. These **32 events are adjacent callbacks, not 32 independent failures**. The 49 scenario checks passed; the report explicitly says the candidate was **not yet uploaded or accepted by AGX** at that recorded stage. [PR #50](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/50).

How's later **Nevaio zone-cover** revision used legal teammate counts to rebalance defending areas and achieved four settled local GPU evaluation games in a fixed mixed lineup; round wins changed **37→42**, and the agent's plant events **4→7** in the documented comparison. The candidate passed AGX admission and version 10 was selected, but the reviewed PR did not provide a controlled official post-activation winning-rate claim. [PR #53](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/53).

### 3.3 AI tools: proposals, verification, human decisions

The course explicitly allocates **40 marks** to experimentation **and AI tool use**. The team did not treat AI-generated code or hypotheses as self-validating. Source records identify ChatGPT/Codex or DSH assistance in repository organization, code modifications, diagnosis, tests, packaging, documentation and technical explanation; claims below are limited to what is logged:

- **Documentation and experiment hygiene.** The initial framework was assembled with Codex assistance. An early DSH draft incorrectly treated platform API docs as higher priority than course grading instructions and omitted some official starter-bundle structure; reviewers corrected both before adoption. This is a concrete example of **human rejection and revision** rather than uncritical copying. [AI use log A000/A001](../docs/ai-use.md).
- **Failure diagnosis.** FPS F002 and AI record A006 used game logs to distinguish a failure to see/approach targets from simply increasing shooting parameters. The proposed perception changes remained hypotheses until tested. This is an example of AI-supported analysis being checked against complete, actual decision denominators. [A006](../docs/ai-use.md) · [F002](../experiments/F002.md).
- **Racing controller development.** R007–R011 identify ChatGPT/Codex-assisted candidate design, source packaging, tests and action replay. Human choices set the risk trade-off and requested different kinds of pace/traffic improvement; the team preserved rollback versions and withheld performance claims until platform testing. [R007](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/56) · [R011](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/60).
- **FPS comparative testing.** F005 documents Codex-assisted execution/reporting of a fixed four-condition ablation, including negative and mixed results. The combined intervention was not declared best merely because it used more features. [F005](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/37).

**[REQUIRES MEMBER INPUT]** Each of the five members must confirm the particular AI tools they actually used, prompting/iteration examples, generated vs human-written content, validation performed, and rejected suggestions. The present repository's main-branch AI-use log is incomplete relative to later PR branches and does **not** justify assuming all members used identical tools or that AI performed training in the cloud.

## 4. Official Results, Limitations and Reflection (10 marks)

### 4.1 Verified examples versus final competition result

The reviewed evidence supports individual official observations such as Racing V4 Highland P2 and FPS v3.1's nine-match sample. It does **not** establish which Racing ZIP or FPS package is presently activated for the course's registered grading account, whether both competitions have qualifying scores, or the final **class-specific** ranks that determine the 20 competition marks.

| Required final result | Racing | Tactical FPS |
| --- | --- | --- |
| Registered course grading account | **[VERIFY]** | **[VERIFY]** |
| Platform competition identifier | **[VERIFY]** | **[VERIFY]** |
| Final activated version ID and source checksum | **[VERIFY]** | **[VERIFY]** |
| Last valid match and replay | **[VERIFY]** | **[VERIFY]** |
| Valid ranking/settled result before cutoff | **[VERIFY]** | **[VERIFY]** |
| Final class ranking and score | **[VERIFY]** | **[VERIFY]** |

These blank fields are deliberately not replaced with a historical snapshot or a PR's claimed upload readiness. A GitHub candidate, an accepted ZIP, an enabled version and a rated match are distinct states. [Submission records](../experiments/submissions.csv) · [Events](../experiments/SUBMISSION_EVENTS.md).

### 4.2 What worked and what remained uncertain

Our most consistent engineering success was **reproducibility of decisions and failures**: controllers were frozen with checksums, qualifying/race faults were tracked separately from strategy performance, and local ablations or history replays exposed problematic behaviour before claiming improvement. Racing's V4 completed the dry Highland race in second place with a compliant pit stop. In FPS, code-level fixes removed identifiable action conflicts, and later tests explored bomb placement, zone support, sound and scanning.

The principal limitation is that **official AGX evaluation changes opponents, maps, weather and teammate compositions**. Even the reported v3 vs v3.1 FPS win-rate difference is not a matched trial. Racing counterfactual replay cannot generate the next observations that the new steering or throttle would induce. FPSLab quick results have simulator and clock mismatches. Large video/decision logs for several investigations were only maintained by their owners, not in the shared repository. We therefore report negative examples and incompletely verified versions without changing their status.

Further work, **not claimed as completed**, would include final registered-account verification, evaluating chosen race versions under multiple weather/track conditions, matched seeds and sides for FPS, targeted decision tests for bomb objectives, and independent checks of final active strategy source identities.

## 5. Teamwork and Individual Contribution (10 marks)

The shared allocation identifies **two Racing members, Yuxiao-Liu233 and QiuQiu-xuan**, and **three FPS members, Zqqq-qq, HowseaonLink and Jun040504**, with common responsibility for evidence and final-report coordination. This is a development allocation; in-game five-player teams and match assignments are not inferred from it. [Member allocation](../docs/contributions.md).

| Contributor (GitHub handle, provisional) | Verified/documented AGX contribution to describe | Final confirmation |
| --- | --- | --- |
| Yuxiao-Liu233 | Racing design, tyres/pit and controller improvements; recorded platform V4 races; candidates V4.5–V4.9, off-line checks and evidence; coordination and first AGX report assembly. | **[OWNER REVIEW REQUIRED]** |
| QiuQiu-xuan | Racing baseline/setup tests and early failing-case diagnoses (R003–R006); recovery guards, CPU validation, v8 GPU validation proposal and peer-review role. | **[OWNER REVIEW REQUIRED]** |
| Zqqq-qq | FPS v3.x iteration, bomb objective routing and conflict corrections; multi-member GitHub coordination; F008 evidence and review. | **[OWNER REVIEW REQUIRED]** |
| HowseaonLink | FPS official F001/F002 evidence and diagnosed v3.1; platform/runtime validation and Nevaio zone defence revision with GPU checks. | **[OWNER REVIEW REQUIRED]** |
| Jun040504 | FPS v0.1 strategy, 53 scenario regression checks, F005 80-game four-arm sound/scanning ablation and reproducibility records. | **[OWNER REVIEW REQUIRED]** |

**[VERIFY]** Map these accounts to the assignment's registered real names/student IDs, confirm each contribution with the actual member, and describe **work completed by the submission freeze**, not just candidate PR intentions. Evidence and peer-review records should be cited rather than pasting private account data into public files.

## 6. Conclusion

Our AGX work illustrates two related problems: fast reactive control under racing physics and robust action prioritization under partial tactical observations. In Racing, reliable pit-stop and road-boundary constraints were often at least as important as higher target speeds. In FPS, engagement and objective decisions depended on consistent action-state handling, not just more aggressive combat. Documented official match observations, local ablations, negative cases, checksums and AI-assisted iteration provide a transparent account of the engineering process. Before the report is finalized, the team must verify the **registered-account final status**, update any late platform results, reconcile all member contributions and ensure the submission satisfies the official Moodle requirements.

## References and Evidence Index

1. Course instructions archive: [Assignment Instructions PDF](../docs/course/2026-11-12-assignment-instructions.pdf) and [team summary](../README.md) (the official PDF/most recent Moodle announcement takes precedence).
2. Team experiment records and official platform event identities: [Racing/Formula PRs #29–#60](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pulls?q=is%3Apr+Racing), [F001](../experiments/F001.md), [F002](../experiments/F002.md), [F005](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/37), [F008](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/50).
3. Version/upload distinctions: [submission event register](../experiments/SUBMISSION_EVENTS.md), [submission index](../experiments/submissions.csv), and branch-specific candidate release bundles.
4. AI-assisted development and critical review: [AI use register](../docs/ai-use.md), [team evidence rules](../docs/recordkeeping.md), and member-specific contributions/PR records.

**Bibliography note:** These are *project evidence references*, not a complete scholarly literature bibliography. Replace or augment only if the course explicitly requires formal academic citations. Do not present a GitHub PR as a peer-reviewed scientific paper.

---

### Pre-submission owner checklist (not part of the graded argument)

- [ ] **Course account / due date:** Verify the original 26-page assignment instruction and Moodle \`Assignment_Final_Report\` settings, including whether the submission is **one team report**, one report per individual, or another arrangement. Moodle's observed December 18 deadline is not sufficient by itself to confirm submission mode.
- [ ] **Racing (Yuxiao + Qiu):** supply the final grading-account version ID, source hash, effective vehicle design, actual official ranking, best verified match/replay, and review of R003–R011.
- [ ] **FPS (How + Zqqq + Jun):** supply the final grading-account version ID, source hash, official ranking and selected representative platform matches; identify which local candidates were or were not deployed.
- [ ] **Each member:** sign off registered full name, student ID where required, module contribution, AI tool use and personal validation claims.
- [ ] **Editor:** reconcile shared experiment indices with PR-only branches, preserve unmerged evidence links; cut repetition only after evidence is reflected in final text.
- [ ] **Whole team:** review the actual final file, correct page/word count and figures to course requirements, export PDF/DOCX as accepted, and preserve Moodle upload confirmation.
