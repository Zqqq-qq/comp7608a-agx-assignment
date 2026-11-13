# 正式对局逐场索引

每场正式比赛一行；同一版本重复比赛可以共享一份参数清单。已记录 FPS 4 场（2 场作废、2 场有效，见下表）。不要把合成输入、上传检查、本地模拟或未完成任务计作正式对局。

| 记录ID / match ID | 游戏/赛事/账号 | 记录人 / 采集时间 | 实际平台版本及确认依据 | 版本清单 / 包hash引用 | 实验编号或非实验 | 赛道/地图/阵营/条件与对手信息 | 完成/故障/结算状态 | 真实结果 / 指标 / 证据或详情 | 更新时间 / 缺口 / 更正记录 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `1341d250-907b-41aa-808d-7bc2c9f58639` | FPS / `2a97f94f` / hx l（seat 5，team 1） | HowseaonLink / 2026-11-14 00:45 | v1：bundle `854117fa`、version `f5850dab`、包 sha256 `b9257e663eb1…`；依据 submissions.csv 与 API bundles | [fps/BASELINE.md](../fps/BASELINE.md) | F001 | 地图未保留；队友对手随机 | 完成但**作废**：`void_reason=platform_terminated` | 回合 7:13 负，**不计成绩**；[对局页](https://agx.cool/#/matches/1341d250-907b-41aa-808d-7bc2c9f58639) | 2026-11-14 00:45 首次补录 |
| `64516dda-9c54-4d04-a557-ec94760a27fb` | FPS / `2a97f94f` / hx l（seat 3，team 0） | HowseaonLink / 2026-11-14 00:45 | v1：同上 | [fps/BASELINE.md](../fps/BASELINE.md) | F001 | 地图未保留；队友对手随机 | 完成但**作废**：`void_reason=platform_terminated` | 回合 10:13 负，**不计成绩**；[对局页](https://agx.cool/#/matches/64516dda-9c54-4d04-a557-ec94760a27fb) | 2026-11-14 00:45 首次补录 |
| `411a8c40-111c-40f8-8b09-5ecea4247ae0` | FPS / `2a97f94f` / hx l（seat 8，team 1） | HowseaonLink / 2026-11-14 00:45 | v2：bundle `d7dfa944`、version `f0ab6ec9`、包 sha256 `79541cbda794…` | [fps/BASELINE.md](../fps/BASELINE.md) | F001 | `nevaio-r3-v54`；对手为真实账号（同场含 Zqqq-qq） | 完成、有效、`faults=0` | 回合 **3:13 负**；[对局页](https://agx.cool/#/matches/411a8c40-111c-40f8-8b09-5ecea4247ae0) | 2026-11-14 00:45 首次补录 |
| `bd2dcee5-93f5-4eeb-8743-3a6077b93291` | FPS / `2a97f94f` / hx l（seat 3，team 0） | HowseaonLink / 2026-11-14 00:45 | v2：同上 | [fps/BASELINE.md](../fps/BASELINE.md) | F001 | `mirage-cs2-v54`；对手为真实账号（同场含 QiuQiu-xuan） | 完成、有效、`faults=0` | 回合 **13:2 胜**；[对局页](https://agx.cool/#/matches/bd2dcee5-93f5-4eeb-8743-3a6077b93291) | 2026-11-14 00:45 首次补录 |

- match ID 尚不可得时先用唯一记录 ID，补齐时合并对应条目，不重复计算同场。
- 实际版本来自该场结果/回执；查不到写待确认，不使用当前已启用版本代填。
- 平台未开放的天气、对手版本或隐藏信息写不可得，不猜测。
- 故障/未完成/待结算与胜/平/负或名次分开；无结果不写 0 胜率或平局。
- 需要详细解释时复制 [对局模板](MATCH_TEMPLATE.md)，在本表引用路径；不要求每场都写一篇长文。
- 状态补齐注明更新时间；版本/结果更正保留旧值和依据到详情/关联 commit，不静默删失败行。
- 本地测试对局在实验详细记录中另列，不混入此正式索引。
- 多席位/多账号同场记录不能在团队统计中当成多个独立样本；按 match/分析单位去重。
