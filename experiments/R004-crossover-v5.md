# R004：crossover 撞墙修复（v4 → v5）

状态：v5 已上传并通过准入（version 5）；**尚无比赛结果**，等待下一轮。

## v4 实测失败

20:00 对局 `bcc44669-5482-4b79-afec-6c5a1be3cf30`，crossover，seat 2：

- training metadata：version `e8b67ae0-0bfb-412d-af18-409d1c3b74c8`，source hash `6aa147…`，确认使用 v4。
- qualifying 在 **s=5421.3、n=4.53、v=0、brake=1、damage** 退赛；半宽 6.12，未出界；最近其他车 38.44 m，非接触。
- outcome：unclassified、position 5、0 圈、total 6.933 s。
- 原因：v4 的 `|n|≤4.0`、增益 0.2 触发太晚、修正太弱；车仍到 n≈4.5 撞墙。

## v5 修复

- crossover `s=5300–5450`，`|n|>2.5` 时 `steer -= 1.0*(n-2.5)`；反向同理。
- 真实动作回放：bcc max|n| **3.96**、72eb **3.83**，低于墙约 4.5。
- 仍保留 highland 起跑 -0.2 偏置、干地两种干胎兜底。

## 平台身份

| 字段 | 值 |
| --- | --- |
| bundle | `2cb2e66a-b39e-430f-a185-46e1e7c62035` |
| 版本 | v5 |
| version UUID | `16500f0e-56a0-4670-adc9-c9c511e9b2e6` |
| ZIP | `baselines/racing/python-agent-v5-152030.zip`，1,511,338 B，sha256 `55c6f736…` |
| admission | passed |
| 下一轮 | 2026-11-15T14:00:00Z（22:00 +08:00） |

## 首场要确认

- 是否使用 v5；crossover 是否还在 s≈5421 撞墙；
- 若仍 DNF，下一步需要更早的横向约束/不同行车线，而不是继续加增益；
- highland 起跑与干地进站仍需平台验证。

## 边界

- 不是已有成绩；上传/准入不等于修复成功。
- 模型没有 wall collision，max|n| 只是代理指标；最终以平台对局为准。
