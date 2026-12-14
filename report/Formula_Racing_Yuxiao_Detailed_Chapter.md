# Formula Racing Agent: Strategy, Iterative Development, Experimental Evaluation, and AI-Assisted Engineering

**COMP7608A AGX Assignment — Formula Racing Component**  
**Contributor:** Liu Yuxiao (`Yuxiao-Liu233`)  
**Draft date:** 14 December 2026  
**Document status:** Substantive English draft for personal or team-report integration; **not yet a final submitted version**.

> **Evidence and authorship note.** This section describes the Racing component and my documented participation in it. It distinguishes my experiments from teammate QiuQiu-xuan's work, and distinguishes official AGX platform results from local simulation, historical-state replay, unit tests, and retrospective notes from my previous development conversation. In particular, precise V8–V10 training metrics and R030–R034 post-November experiments are preserved as *historical records pending recovery of their original artifacts*. The final course grading account, activated version, and final ranking were not confirmed when this draft was prepared. This chapter does not claim that an unadmitted candidate won an official competition.

## 1. Introduction and Personal Scope

Formula Racing is an interactive autonomous-control challenge in which a Python agent receives legal observations of the car, the road and nearby traffic, and chooses a driving action. Racing performance depends not only on raw speed but also on completing qualifying, preserving physical stability, managing tyres and fuel, satisfying compulsory pit requirements, and coping with changing weather. The three documented circuits—Parkland, Highland and Crossover—have different geometry and hazards. A race normally includes one qualifying lap and a four-lap main event. Under dry conditions a finisher must use two dry tyre compounds, with the pit stop changing tyres but not refuelling [1]. An apparently fast controller can therefore fail through a wall collision, inadequate wet grip, a late pit decision or the event's absolute time limit.

My initial personal responsibility within the Racing subgroup was vehicle configuration and race-resource management: fuel, tyres, pit timing and legal dry-compound switching. Over the assignment I also led or directed a substantial sequence of controller trials, platform-log analyses, AI-assisted debugging and report evidence collection. The other Racing member, `QiuQiu-xuan`, independently led significant earlier experiments on the starter strategy, CPU/GPU surrogate simulation, vehicle setup and recovery guards. I discuss these as team context but do not attribute their implementation to myself. The FPS subgroup's work is addressed in the separate FPS section of the overall assignment report [2].

The technical goal evolved during development. At first, we needed a reliably admitted agent that could survive and finish a race. We then investigated whether imitation learning could simplify control, whether restrained changes could reduce unnecessary braking, and finally whether precomputed racing lines and opponent replays could support higher pace. I did not treat these as one uninterrupted model-training pipeline. They were several distinguishable, sometimes parallel, development lines; identical-looking names such as `v8`, `V4.8` and platform `v4` do **not** identify the same controller. This distinction is essential when analysing a result or claiming a contribution.

## 2. Strategy and Implementation

### 2.1 Agent structure and legal observations

The agent's `act(observation)` function returns legal driving controls computed from current and previewed information. The observed fields used in the documented controllers include longitudinal speed, lateral displacement from the track centre (`n`), heading error, yaw rate, upcoming curvature and available road width, wetness and rain conditions, tyre temperature/wear/compound, fuel and ERS state, race phase, lap and pit status, and the relative positions and speeds of nearby rivals. Some later candidates use precomputed track-line data loaded locally from `paths.npz`, not hidden states of other competitors.

The principal actions are continuous throttle, brake and steering commands, plus discrete ERS/aerodynamic settings, pit request and compound selection. A valid policy must also respect the platform's output schema and packaging rules. A ZIP that runs locally but contains an invalid folder entry or an unsupported NPZ type is not deployable; my development history includes both kinds of errors.

I designed the workflow around separate functional modules rather than a single unexplained rule: (i) reference-line selection and lateral tracking, (ii) speed target and anticipatory braking, (iii) traction and stability protection, (iv) traffic and overtaking, (v) energy management, and (vi) tyre/pit decisions. This functional description represents the family of controllers. Individual versions used different parameters and, especially in the late R030 branch, different path structures; the description does not imply that all versions shared one exact implementation.

### 2.2 Lateral control and track-boundary management

Early controllers predominantly tracked a centre or target line using lateral error, heading error, yaw feedback and road curvature. Their conceptual structure can be expressed as

\[
\delta = \delta_{\mathrm{feedforward}} + \delta_{\mathrm{lateral}} + \delta_{\mathrm{heading}} + \delta_{\mathrm{yaw}},
\]

where `delta` denotes the chosen steering command. This expression explains the control architecture; it is **not** a literal claim that every submitted version used identical gains. The operational difficulty was that wet traction, walls and traffic could make an otherwise reasonable steering target unsafe. Fixed lateral thresholds were not always sufficient: one Crossover incident involved contact/damage at a lateral position that was still inside the nominal road half-width. Qiu's early R004 correction consequently moved the protection trigger earlier and increased the recovery response [3].

Later speed-oriented candidates preserved explicit guards for yaw, heading error, slip and available lateral clearance. The R030–R034 line, discussed below, additionally used precomputed road trajectories and differentiated *deviation from the planned racing line* from *distance to actual track boundaries*. This matters because a legitimate racing line may intentionally move away from the centre. Treating every large centreline offset as dangerous can make a controller brake unnecessarily even when sufficient space remains.

### 2.3 Speed planning and anticipatory braking

The main speed-planning problem is to balance a high straight-line target against the speed at which the car can negotiate the next bend. A useful physical approximation relates curvature `kappa`, available lateral acceleration and permitted speed:

\[
v_{\mathrm{curve}} \approx \sqrt{\frac{a_{\mathrm{lat,max}}}{\max(|\kappa|,\varepsilon)}}.
\]

To reduce speed before rather than inside a bend, backward planning can use a deceleration envelope of the form

\[
v_i^2 \leq v_{i+1}^2 + 2 a_{\mathrm{brake}}\Delta s.
\]

These equations are explanatory approximations, not complete source-code listings. Actual variants also applied weather factors, local speed caps, slip constraints, traffic limits, road-width margins, and braking hysteresis. If these mechanisms disagree, the driver can become excessively conservative; if they are weakened without a safety gate, the agent can arrive at a corner too fast.

From V4.5 onward, I requested improvements to pace **without indiscriminately removing stability checks**. The work began with small, conditional increases in medium corners and limited brake release. Subsequent versions widened the available acceleration only when forward track preview, body stability and traffic separation made it plausible. The V4.9 experiment explored more aggressive corner speed, straight-line targets, ERS and pit timing simultaneously; because these controls interact, a passed unit test alone was never grounds to claim a faster official race [4–8].

### 2.4 Tyres, fuel, wet weather and pit strategy

Tyre and fuel management was an explicit part of my individual role. A racing controller must track the starting compound, condition and temperature, whether a legal dry-compound change has occurred, and when to request the pit stop. The policy must distinguish a *requested* stop from a stop that actually took place. For the original personal V3.1/platform V4, I focused on a dry-race pit/compound rule correction while keeping the existing conservative driving behaviour. Its frozen two-file ZIP subsequently appeared in two Highland official records with no agent faults, including a completed four-lap dry race with one pit stop [9]. The success confirms the behaviour in that observed event, not across every track or weather condition.

Wet weather adds a second resource problem: tyre grip and stability can change sharply, but a discrete, poorly bounded wetness multiplier can create numerical errors or unnecessarily low speed targets. I later investigated continuous wetness-dependent reference-line blending, tyre-grip estimation, and separate dry/rain setup entries in the Wet Fusion candidate. These were tested in historic-state replay and synthetic-state checks according to the earlier development archive; platform acceptance of the final package was **not** established [10].

### 2.5 Traffic following, overtaking and ERS

Traffic can dominate race pace even when the base corner controller is adequate. A real Highland V4.5 extremely wet log recorded 23,237 race decisions; **14,490 (62.4%)** had a target speed limited by a car ahead, and **7,260 (31.2%)** occurred with front/rear slip. Simply raising throttle under these conditions risks rear instability or a collision. I therefore directed a stateful passing-lane experiment: the policy could select a bounded lateral offset only on a sufficiently wide, straight and stable segment, and release part of the following cap only after *actual* lateral separation, rather than predicted separation, was observed. Sliding, unstable yaw, a narrow road, pit entry or another nearby car cancelled the manoeuvre [5].

Later candidates extended the initiation range, reduced the required closing-speed advantage, and increased ERS use on stable straights while still maintaining conditional safety restrictions. These are documented control-design changes, **not** a claim that the new versions executed more successful overtakes. For example, the V4.6 historical-state replay reported 24 overtaking-intent starts; an intent counter is not an official completed-overtake count.

## 3. Development and Iteration History

### 3.1 Team baseline and early failure analysis (R001–R006)

The unmodified official starter supplied a useful benchmark. In the first archived official Parkland event, it qualified P2 and finished **P2/10 in 435.05 s**, 3.61 s behind the winner, as the conditions became wetter. This was an official starter outcome, **not** a claim that I invented the controller [11]. In a separate line of early work, Qiu calibrated an approximate simulator, studied first-lap walls and setup alternatives, and diagnosed failures of the R003/R004 and R005/R006 versions. In Crossover, one v4 qualifying failure occurred around track distance 5421.3 m with lateral offset about 4.53 m, zero speed and damage. In the next iterations, the team moved guards earlier and restored a more conservative vehicle setup after multiple qualifying DNFs [3,12].

These cases influenced the engineering approach of my later versions: speed gains are irrelevant without valid qualifying, boundary recovery, and a reliable race strategy. They also illustrate why development ownership must be separated: I used and reviewed lessons from these team records, but Qiu was the primary implementer and experimenter of those early R002–R006 studies.

### 3.2 Learning-based control line: V8–V10, and a separate V11 platform baseline

One of the more instructive phases was an attempt to imitate a rule-based V8 controller with supervised learning. **The following precise training values come from my recovered earlier development conversation; the original training scripts, model packages, train/test split and complete simulator logs have not yet been independently retrieved into the current report repository.** I retain the original numerical record rather than presenting it as a newly reproduced experiment.

| Local experiment | Model or change | Historical offline metric | Historical closed-loop outcome |
| --- | --- | --- | --- |
| V8 | Preview-based rule controller with line and wall protection | Reference policy | One reported wet Parkland four-lap local completion; other tracks exhibited failures |
| V9 | Ridge Regression trained on 13,057 teacher-action decisions with 43 steering features (reported regularisation `lambda=10`) | MAE 0.009036; RMSE 0.020143 | Left the track rapidly in local closed-loop rollout |
| V9.1 | Extra Trees steering imitation, 32 trees | MAE 0.004803; RMSE 0.012953 | Left the track at approximately 26.07 s in the reported local rollout |
| V10 | Hybrid safety-oriented changes around the V8 controller | Four reported paired Parkland local trials | All four completed four laps, but time differences largely cancelled; no established pace gain |

The Ridge model reportedly used 43 input features describing vehicle state, road preview and periodic track position. Extra Trees reduced single-step steering error further, but its closed-loop failure showed a central limitation of behaviour cloning: a small action error changes the car's next state, and subsequent observations can depart from those in the teacher's original trajectories. The result is *compounding distribution shift*. More accurate open-loop regression is not sufficient evidence of safe autonomous driving.

V10 therefore returned to explicit feedback and guardrails. In the four archived paired Parkland simulations, the V10–V8 elapsed-time differences were approximately −0.134, −0.034, +0.134 and +0.034 s, which cancel overall. These results support maintained local completion in those conditions, **not improved official speed**. An attempted deployment also encountered ZIP directory-member and NPZ string-array type/shape problems. I treated these as real deployment engineering failures rather than disguising them as model-quality problems. No verified Racing PPO or end-to-end deep-RL training result is claimed here.

A **different** personal V11 preview controller was archived with two official AGX races. The frozen ZIP (`platform_v11_preview_pilot_20261121.zip`, SHA-256 `381c4ae9a1086657adaebb380f85e1b35fda60253fce76e450ce96841c913bed`) is associated with platform version `7ddc947a-f628-4219-b76c-32cc575f6bfa`. Highland classified the car **P1/10**, with a best lap of 223.698 s, but it completed only three laps when the absolute time limit ended the event. Parkland gave **P5/10** after three laps, best lap 177.405 s. Thus, Highland was *classified first at the time limit*, **not** a fully completed four-lap win. These results are verified as separate platform records in PR #51 [13].

### 3.3 Personal platform V4: a stable pit-compliant reference

The personally archived platform **V4** is my internal **V3.1 dry-pit fix**, not Qiu's earlier same-named v4. Its ZIP SHA-256 was `582af5fca78dba432426bd50b4b3873cd842fa6b373e1801bd1a6070ba0f4d38` and the corresponding platform version ID was `ec69610c-9df0-43f4-aa26-d3b357633408`. The two archived Highland games used this same version:

| Official Highland condition | Race position | Recorded laps | Best lap | Observed pit / agent status |
| --- | --- | --- | --- | --- |
| Dry; job `46eb1979-a997-4125-9724-37031fb7ff1e` | **P2/10** | **4 completed** | **178.736 s** | One pit stop; zero action faults |
| Wet; job `70802ea8-e03e-4f13-9c2b-9a5d843cbe5c` | **P2/10** | **3 at absolute time limit** | **219.789 s** | Zero action faults; not a four-lap finish |

This was the strongest documented example of the original pit-focused strategy functioning in a real race. It also showed the remaining pace gap: even in the dry Highland match, the winner's best lap was 167.007 s. We therefore moved from mere compliance to speed and traffic optimisation without replacing the stable package before collecting evidence [9].

### 3.4 Personal V4.5–V4.9: speed, overtaking, ERS, and pit timing

My V4.x sequence formed an iterative engineering experiment, with each candidate preserving a frozen source, ZIP identity and verification record. Some candidates were initially recorded as *not uploaded*; later real matches associated with a source hash are treated as new evidence without rewriting the earlier status of the PR.

| Version / record | Main development question and design change | Recorded validation and outcome |
| --- | --- | --- |
| **V4.5 / R007** | Could a stable, centred car take certain medium corners slightly faster? Additional speed target ≤1.25 m/s, throttle ≤+0.12 and brake release ≤0.055 versus frozen V4.4. | 9/9 tests; 70,631 historical V4.4 decisions reproduced with zero mismatch; 386 bounded changes (0.55%). A subsequent *real* extremely wet Highland race using the matching ZIP was P4/10, two laps at the time limit, `unclassified`. [4,5] |
| **V4.6 / R008** | Was poor wet pace caused partly by overly restrictive following? Added an explicit passing-lane state, bounded lateral target ≤2.55 m and stability checks. | 9/9 tests; 29,918 prior V4.5 actions reproduced; 3,972 bounded counterfactual steering changes. A later actual V4.6 export reported qualifying P8, race P4, three laps, best 210.873 s, ended at the time limit. [5,7] |
| **V4.7 / R009** | Could independent baseline lap speed improve, including qualifying? Limited mid-bend target increase ≤1.8 m/s, additional throttle ≤0.10 and brake release ≤0.035, enabled only under stable conditions. | 8/8 tests; 47,914 old decisions used in replay; 2,746 bounded longitudinal changes; no official V4.7 race documented in reviewed PR. [6] |
| **V4.8 / R010** | Could long straight previews and earlier passing initiation raise pace? Required about 180 m of suitable straight, increasing dry target by up to 5 m/s and very-wet target by 2.8 m/s, with traffic/slip guards. | 8/8 tests; 72,960 historical decisions checked. Later official V4.8 records exist, including a P10/10 three-lap match with 166.429 s best lap; their match conditions differ from earlier P4 events. [7,8] |
| **V4.9 / R011** | Combine faster bends, straight/ERS attack, wider passing trigger and temperature/wear-sensitive pit delay. Conditional mid-corner target increase up to 3.2 m/s; dry straight allowance up to 7 m/s. | Python compilation, ZIP byte identity and **7/7 CI tests** passed. The reviewed PR has **no independently confirmed AGX closed-loop/admission result for the V4.9 ZIP**. [8] |

**Interpreting the sequence.** V4.5's replay demonstrated that only 0.55% of historical actions changed; this was useful for establishing a minimal intervention but also suggested its speed benefit might be small. The subsequent wet Highland log revealed that nearly two-thirds of race decisions were traffic-capped, which led to V4.6's explicit passing mechanism. V4.6's later real P4 outcome did not prove that these passing changes caused a gain; weather, opponents and race termination differed. V4.8's official P10 outcome further cautioned against inferring that increasing nominal speed targets would automatically produce good race results. Finally, V4.9 deliberately combined four interacting mechanisms and therefore required a more demanding controlled comparison than we had completed. These results reinforced my decision to retain source-hash attribution and separate *candidate correctness* from *competitive effectiveness*.

### 3.5 Externally supplied R030 and my later R031–R034 direction

After the V4.x tests, I introduced an **externally supplied racing-line controller** represented in the older development conversation as **R030**. I selected it as a promising comparative starting point because it reportedly used precomputed, track-specific lines and more ambitious speed planning. Its **original source author, provenance and permission status remain to be verified**. I did not write the original R030 path planner from scratch, and I do not claim it as an original contribution; my work concerned supplying and evaluating this candidate, identifying problems, choosing revised packages, and directing subsequent AI-assisted modifications.

The following detailed results are documented in my earlier-chat retrospective archive but have **not** been independently reproduced in this current report turn from the original R030–R034 ZIPs and full logs. They are retained as historical observations and engineering decisions, not final competition achievements.

| Development line | Specific issue and change | Historical evaluation status |
| --- | --- | --- |
| **R030 original / Fixed** | A high-wetness lateral-grip expression could become negative before a square-root calculation; a low-speed counter was reset too often; passing logic could release following caps based on *planned* rather than *actual* clearance. The user-supplied `Fixed` package restored a compatible seven-array `paths.npz` structure and 9 kg fuel setting. | Archived Fixed ZIP SHA-256 `1150a31ebadcf14b322f0076720941863fc70c7515889fa37685fc4663f03a4a`. Historical log `749c322d-c08f-42f2-89ac-740a5f445b98` was attributed to it through matching source hash, and recorded Parkland P9/10 after two laps, `unclassified`. Original files need renewed inspection. [10] |
| **R031–R032** | Repair numerical stability, preserve stateful low-speed recovery, require physical lateral separation for passing, and regenerate the candidate using the actual Fixed package layout. | Retrospective records describe **21,039** open-loop decision checks and 7–8 unit checks. No independent AGX race gain proven. [10] |
| **R033 Champion Pace** | Use a public Highland winner's observed line and speed to relax clearly conservative Highland corner targets. A fixed wet lateral-offset guard, inherited elsewhere, still forced the target toward 18 m/s above an offset threshold. | Historical platform export `54728f5a-5dbe-4da0-80c8-fed878577f5c`: dry Parkland qualifying P1, but very wet race P8, two laps, `unclassified` at the time limit. Source identity and detailed metrics remain provisional until raw export/ZIP are independently rechecked. [10] |
| **R034 All Circuits** | I explicitly rejected optimisation around only Highland or Parkland, because the competition randomly selects three different circuits. The candidate shifted to comparing actual left/right road widths and stability across all circuits. | Historical replay showed fewer coasting-like responses to the old Parkland states; **not** a measured change in new-race elapsed time. [10] |
| **R034 Wet Fusion Upgrade** | A separate `UpgradedDriver` with continuous wet-line blending, tyre-grip estimates, variable speed envelope, resource management and four precomputed arrays. | The archive reports 63,230 historic-policy calls and 4,830 synthetic-state tests. The final platform upload was not completed because login was unresolved. **No admission, activation or official result has been established.** [10] |

The R033 example is a particularly useful diagnostic. In the archived export, the car took **pole position in dry qualifying** but became extremely slow in the wet race: its reported median race speed was around **18.094 m/s** at mean wetness near **0.900**, and the source description contained a guard reducing the target to **18 m/s** when a fixed lateral offset threshold was exceeded. This does not prove that one line of code caused every slow moment, but it is a plausible mechanism that can be checked against recorded observations. It also demonstrates why qualifying success cannot substitute for a robust full-race evaluation.

I also provided public champion replay files to analyse external driving behaviour without using prohibited hidden states in the live agent. The archive reports that a Highland winner achieved a fastest lap of 106.710 s and used substantial throttle and ERS. Those comparative statistics are **secondary analyses of public replay data**, not possession of the champion's source or proof that our car had an identical design. The practical decision was to use observed pace as a diagnostic reference while retaining legal observations and checking track/tyre safety constraints.

## 4. Experimental Evidence and Assessment

### 4.1 Evidence hierarchy and version attribution

To prevent overstated claims, I distinguish official AGX settlement (**P**), local closed-loop simulation (**S**), replay of previously recorded observations (**O**), isolated unit/CI verification (**U**), and conceptual proposals (**D**). A platform result supports a claim about that specific race; it does not establish that a single code change caused the difference. A local simulator supports behaviour in its particular physics approximation. An offline replay can show exactly which actions would differ under **old states**, but cannot generate the new road positions, tyre states or rival interactions that those actions would create.

Version identity also matters. We used platform version UUIDs, archive job IDs, candidate commit identifiers, and SHA-256 checksums to avoid misattribution. A filename is not sufficient: the retrospective account notes that a package named `python-agent-v8.zip` contained the **V4.8** straight/pass controller rather than the earlier learning-era V8. In one archived R030 case, comparing a job's reported source hash against the Frozen Fixed ZIP prevented us from attributing that race to a later AI-generated R032 or R033. Such distinctions are essential for a credible experiment report.

### 4.2 Selected official outcomes

The most useful official-result comparison is deliberately **descriptive**, because the games used different seeds, tracks, weather, opponents and sometimes only partial lap counts.

| Policy / archive | Circuit | Official position | Laps and status | Evidence |
| --- | --- | --- | --- | --- |
| Unmodified official starter R001 | Parkland | P2/10 | 4 completed; 435.05 s | PR #12, job `eb95a1bc…` |
| My platform V4, dry | Highland | **P2/10** | **4 completed**, one pit; 178.736 s best lap | PR #54, job `46eb1979…` |
| My platform V4, wet | Highland | **P2/10** | 3, absolute time limit; 219.789 s best lap | PR #54, job `70802ea8…` |
| My V11 preview | Highland | **P1/10** | 3, absolute time limit; 223.698 s best lap | PR #51, job `13d1bd06…` |
| My V11 preview | Parkland | P5/10 | 3, `finished`; 177.405 s best lap | PR #51, job `c0daf285…` |
| My V4.5, extremely wet | Highland | P4/10 | 2, `unclassified`, absolute time limit; 249.358 s best lap | PR #57, job `f3fc8871…` |
| My V4.6, very wet | Circuit in linked record | P4/10 | 3, time limit; 210.873 s best lap | PR #59, job `07084b2a…` |
| My V4.8 | Circuit in linked record | P10/10 | 3; 166.429 s best lap | PR #60, job `b03c5c17…` |
| R030 Fixed (historical extract) | Parkland | P9/10 | 2, `unclassified`; 221.532 s best lap | Job `749c322d…`, unrefetched archive |
| R033 (historical extract) | Parkland | Qualifying P1; race P8/10 | 2, `unclassified`; 222.646 s best lap | Job `54728f5a…`, unrefetched archive |

The table keeps the original status distinction: being classified P1 at a time limit is not the same as completing the nominal four-lap distance. The last two rows should be moved to a separately labelled *retrospective evidence* table if original logs remain unavailable when the final report is submitted. Neither position is the final *course grading-account rank*, which was still unconfirmed.

### 4.3 Key negative results and what we learned

First, **vehicle reliability and competition validity precede raw speed**: Qiu's early Crossover qualifying failure illustrates that a controller can encounter wall/damage problems even when a simple centreline criterion seems acceptable; my V4 pit fix illustrates why completing legal race-resource actions matters. Second, **single-step machine-learning accuracy does not demonstrate closed-loop safety**: the historical Ridge/Extra Trees experiments improved offline steering MAE but still drifted out of the teacher-state distribution. Third, **faster set-points are not necessarily faster races**: V4.5's changes were rare, V4.6 faced heavy wet traffic/slip restrictions, and the documented V4.8 race achieved P10 under different conditions. Fourth, **safety rules can themselves be the bottleneck**: the late R030/R033 account identifies a fixed 18 m/s wet limit that may have been triggered despite available racing-line clearance. Finally, **optimising one track fails to address an all-circuit objective**: the platform's random selection motivated my R034 three-circuit review.

There is no fully controlled cross-version AGX experiment here with fixed opponents and weather; ranking differences should not be reported as causal effects or statistical significance. For this assignment, the value of the evidence is the transparency of what was measured, which hypotheses were rejected, and what subsequent decisions those observations motivated.

## 5. AI-Assisted Development and My Decisions

AI tools (primarily ChatGPT/Codex in the documented Racing work) assisted with interpreting the AGX input/output schema, generating candidate source edits, building tests and audit scripts, checking package layout, parsing game logs, suggesting diagnostic hypotheses, and assembling evidence into GitHub PRs. These activities accelerated implementation and made it feasible to inspect thousands of decisions. However, a generated candidate was never automatically an accepted race improvement. I supplied the problem definition, selected or rejected proposals, brought actual platform logs and source packages into the conversation, and required real evaluation before accepting a performance claim.

The following cases best demonstrate the *human → AI → evidence → revision* cycle, rather than merely listing prompts:

1. **Choosing closed-loop reliability over offline ML accuracy.** After V9/V9.1 steering regressors reportedly reached low MAE but their local rollouts failed, I treated complete simulated laps as the decisive criterion. This shifted attention back to stable feedback and guarded hybrid control rather than simply minimizing prediction error.
2. **Repairing deployment compatibility rather than continuing theoretical optimisation.** When candidate packaging failed, I provided a known submit-compatible Fixed ZIP and explicitly required later edits to preserve its file structure. This changed the development path and highlighted that Python syntax correctness is not sufficient for platform admission.
3. **Defining a safe version of aggressive overtaking.** In response to V4.5's **62.4%** traffic-capped decisions under severe wet conditions, I asked for more proactive performance while retaining collision, slip and road-width limits. The result was V4.6's bounded passing-lane state, not indiscriminate throttle increases.
4. **Using actual race outcomes to challenge optimistic descriptions.** I repeatedly provided official logs and required the AI to distinguish a good qualifying result, a classified finish, a partial-lap race and a successful four-lap finish. A platform P10 result could not be explained away by offline tests passing.
5. **Redirecting track-specific optimisation toward the real evaluation setting.** After the Highland champion-replay analysis, I pointed out that Parkland, Highland and Crossover are all selected by the platform; therefore, fixing only Highland or Parkland was insufficient. This was the explicit motivation for the R034 all-circuits protection/pace review.
6. **Maintaining provenance of external work.** I supplied R030 as a comparative external candidate and asked for modification and testing. The external baseline and its author must be credited appropriately; the modifications, debugging and decision process are distinct from original algorithm authorship.

This process has limitations. AI analysis can misidentify a deployed version, confuse the final status of a PR with later platform results, or overstate an open-loop replay as a successful live test. I used frozen hashes, actual job metadata, negative cases, and explicit *not tested* labels to reduce these errors. The original prompt conversations and artifacts should remain available as supplementary evidence where permitted, but the report's factual conclusions must be defensible without relying solely on AI-generated narrative.

## 6. My Individual Contribution and Team Collaboration

My identifiable responsibilities were the vehicle design/resource-management line, the dry-compound pit fix and its live Highland evidence, the V4.5–V4.9 performance-oriented controller experiments, the provision and interpretation of official AGX exports, the local learning-based steering investigations documented in my prior conversation, and the selection, debugging and generalisation review of externally supplied R030–R034 candidates. I used AI tools to accelerate code generation, audits and explanation but retained responsibility for defining objectives, supplying evidence, checking results, and selecting subsequent tests. I also prepared the Racing-specific technical narrative for the final AGX report.

QiuQiu-xuan's independent contribution was significant and different: official starter setup, simulator calibration and early Racing experiments R002–R006, control protections, and an independent wet-BC/GPU validation proposal. I learned from and referenced these experiments without presenting their code as mine. The remaining teammates' FPS development, team coordination and full-class grading-account management likewise should be described in the shared project contribution section, based on their own verified records [2,3,12].

For a **personal submission**, this section can be written in the first person with a short contextual summary of the rest of the team. For a **single team submission**, it can become the Racing subsection written in a consistent third-person voice. The technical evidence and authorship boundaries should remain unchanged in either case.

## 7. Limitations, Outstanding Verification, and Conclusion

Several constraints remain before final submission. The exact account registered for course grading, the last officially activated Racing package, and the final class rank had not yet been confirmed. My original V9/V9.1 model artifacts and all V8–V10 local simulation logs were not re-audited in this draft, so their numerical results are marked as retrospective. The same applies to several R030/R033 packages and platform exports: their detailed history is useful, but an independent source/hash recheck is needed for publication-level claims. The originating author and permission details of the R030 baseline also require confirmation. The Wet Fusion package did not have a verified platform admission or competition result. No candidate in this report is claimed to have trained and deployed a deep-RL/PPO Racing model without corresponding logs.

Overall, my Formula Racing work moved from pit-compliant, rule-based control toward increasingly data-informed and physics-aware evaluation. The strongest verified practical result was the personal platform V4's four-lap Highland P2 with a legal pit stop; V11 provided another two platform-backed examples, including a P1 classification under a three-lap time-limited outcome. The learning-based steering tests and later pace optimisation exposed important limitations in offline metrics, closed-loop stability, deployment formats, wet-grip calculations and over-conservative safety constraints. AI tools were valuable for producing implementations and diagnostics rapidly, but the central decisions—what to optimise, which failure to trust, when to revert, and how to test across all three circuits—required active human oversight. The main lesson is that a credible autonomous racing agent must be judged by **valid, source-attributed, complete competitive behaviour**, not by a low one-step prediction error, a successful unit test, or an optimistic speed target.

## References and Reproducibility Evidence

[1] HKU COMP7608A, *Assignment Instructions*, 12 November 2026, pp. 2–8, 20–25 (course handout supplied for this report).  
[2] Team AGX repository, [contribution allocation](https://github.com/Zqqq-qq/comp7608a-agx-assignment/blob/main/docs/contributions.md) and [AI-use register](https://github.com/Zqqq-qq/comp7608a-agx-assignment/blob/main/docs/ai-use.md).  
[3] QiuQiu-xuan, [R004 collision diagnosis and v5 correction, PR #31](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/31), and [R006 v6 DNF/v7 protection, PR #41](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/41).  
[4] Yuxiao-Liu233, [R007/V4.5 source, replay and tests, PR #56](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/56).  
[5] Yuxiao-Liu233, [R008/V4.6 wet overtaking, PR #57](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/57).  
[6] Yuxiao-Liu233, [R009/V4.7 solo pace, PR #58](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/58).  
[7] Yuxiao-Liu233, [R010/V4.8 straight and passing, PR #59](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/59).  
[8] Yuxiao-Liu233, [R011/V4.9 combined aggressive trial, PR #60](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/60); CI run `45435822391`.  
[9] Yuxiao-Liu233, [personal platform V4 Highland dry/wet matches, PR #54](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/54).  
[10] Retrospective Racing development archive supplied 14 December 2026 from an earlier ChatGPT conversation, titled *HKU COMP7608A — AGX Formula Racing Development, Experiments and AI Collaboration*. Secondary evidence for historical V8–V10 and R030–R034 details; raw log, ZIP and training artifacts pending independent recovery.  
[11] Team starter baseline [R001 official Parkland event, PR #12](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/12).  
[12] QiuQiu-xuan, [R005 setup analysis PR #35](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/35) and [early Racing simulator work PR #28](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/28).  
[13] Yuxiao-Liu233, [personal V11 source, release hash and two verified AGX matches, PR #51](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/51).

### Appendix A. Compact version/evidence identity index

| Archived bundle or experiment | Frozen identifier available | Evidence level |
| --- | --- | --- |
| Personal platform V4 | UUID `ec69610c-9df0-43f4-aa26-d3b357633408`; SHA-256 `582af5fca78dba432426bd50b4b3873cd842fa6b373e1801bd1a6070ba0f4d38` | P; PR #54 |
| V11 preview | UUID `7ddc947a-f628-4219-b76c-32cc575f6bfa`; SHA-256 `381c4ae9a1086657adaebb380f85e1b35fda60253fce76e450ce96841c913bed` | P; PR #51 |
| V4.5 | ZIP SHA-256 `4e50d2d54795daca03061860992aac6e7183e4e904ba7654f919cc6d0caf6e12` | U/O + later P record; PRs #56/#57 |
| V4.6 | ZIP SHA-256 `7c42a7ec1579600b51186fb9b3e8a890881688b29eb3c3a87f6b2db02ff8ecbe` | U/O + later P record; PRs #57/#59 |
| V4.7 | ZIP SHA-256 `3658943b7d15a36a3da19b39ee17dec4008e259f6c3661882b1a90c653023535` | U/O, no P in reviewed PR |
| V4.8 | ZIP SHA-256 `13cb58d245741d73b01c4303617f6bfa57034f82eff69a20af7313e0d0bd2579` | U/O + later P record; PRs #59/#60 |
| V4.9 | ZIP SHA-256 `8094cc408806ee7e4b6ed5062666fe62b242b1cae6da2e1bb31a0afaa62fbe4f` | U/CI; P unverified |
| R030 Fixed (historical) | ZIP SHA-256 `1150a31ebadcf14b322f0076720941863fc70c7515889fa37685fc4663f03a4a` | P asserted in secondary extract; independent refetch pending |
| R034 Wet Fusion (historical) | ZIP SHA-256 `06967e21eeaa9437288fa48fa0f69a19f3a1126189b9c9d6c24a2007600f63e5` | O/U asserted; platform activation not verified |