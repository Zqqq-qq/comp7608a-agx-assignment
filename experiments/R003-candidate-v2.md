# R003：赛车候选 v2（v4）上传与 A/B 记录

状态：2026-11-15 上传并通过准入；**尚无比赛结果**，等待首场新对局使用 v4。

## 候选

- 基础：`baselines/racing/python-agent.zip` 官方 starter（agent.py sha256 `75209f824f2bce550f651a420cac384138b3997eb9db5673f76ce81ece53ae74`）。
- 包装：`agent.py` + `base_agent.py` + `design.json` + `plan.npz` + `mechanics.npz` + `pit_strategy.py` + `start_assist.py`。
- ZIP：`baselines/racing/python-agent-v2-151820.zip`，1,511,338 B，sha256 `6aa147ef4bce9d9b171c062e3c8cd99f2bf15f34f21ccac4b7970e4f9a790826`。
- 改动：highland 起跑 -0.2 转向偏置；crossover `s≈5350–5450` 保持 `|n|≤4.0`；dry 两种干胎进站兜底。
- 单测：`pit_strategy` 6 + `start_assist` 5，共 11 个通过；10 局真实 observation 冒烟通过。

## 平台身份

| 字段 | 值 |
| --- | --- |
| bundle submission | `e95ce555-f02f-4cb7-8f05-a0061a006437` |
| 平台版本 | v4 |
| version UUID | `e8b67ae0-0bfb-412d-af18-409d1c3b74c8` |
| admission | passed |
| 上传时间 | 2026-11-15T10:21:19Z（18:21:19 +08:00） |
| 下一轮 | 2026-11-15T12:00:00Z（20:00 +08:00） |

平台页面说明：上传新版本后，之后新开的对局会使用它；已排队/进行中的对局仍用旧版本。**未显式选择版本**，首场是否使用 v4 待确认。

## 首场要记录

- 赛道、是否使用 v4、完赛/off_track/damage、position、rating 变化；
- highland 起跑是否仍出界、crossover s≈5421 是否仍撞墙、dry 是否触发进站；
- 与 v3 历史（最近 9 局，版本 3）对照。

## 状态边界

- 不是已有成绩；不得把上传/准入写成完赛或排名。
- 若首场仍 DNF，优先修正并上传 v5，或回退到 v3；不继续在坏候选上训练。
