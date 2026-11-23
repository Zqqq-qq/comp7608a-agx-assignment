# 正式对局逐场索引

每场正式比赛一行；同一版本重复比赛可以共享一份参数清单。已记录 FPS 4 场（2 场作废、2 场有效，见下表）。逐场版本归属凡属推断，均标「待确认」。不要把合成输入、上传检查、本地模拟或未完成任务计作正式对局。

| 记录ID / match ID | 游戏/赛事/账号 | 记录人 / 采集时间 | 实际平台版本及确认依据 | 版本清单 / 包hash引用 | 实验编号或非实验 | 赛道/地图/阵营/条件与对手信息 | 完成/故障/结算状态 | 真实结果 / 指标 / 证据或详情 | 更新时间 / 缺口 / 更正记录 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `1341d250-907b-41aa-808d-7bc2c9f58639` | FPS / `2a97f94f` / 参赛账号 hx l（seat 5，team 1） | HowseaonLink / 2026-11-14 00:45 | 按上传与启用顺序推断为 v1；**该场直接证据待确认** | v1：bundle `854117fa-740d-47d7-95d3-dbda527251ec`、version `f5850dab-2df0-4f2b-a0db-2bdc563e1928`、sha256 `b9257e663eb16b307c4c6d258a17d5f5d9e64ea25d2e2c711354b30384c03f46` | F001 | 地图未保留；队友与对手为其他参赛账号，身份不作判断 | 外层 succeeded、rated=true，但 **voided**：`void_reason=platform_terminated`、`void_category=platform` | 回合 7:13 负，按平台字段**不计成绩**；[对局页](https://agx.cool/#/matches/1341d250-907b-41aa-808d-7bc2c9f58639) | 2026-11-14 01:30 按审阅意见修订 |
| `64516dda-9c54-4d04-a557-ec94760a27fb` | FPS / `2a97f94f` / 参赛账号 hx l（seat 3，team 0） | HowseaonLink / 2026-11-14 00:45 | 同上，**该场直接证据待确认** | v1：同上 | F001 | 地图未保留；队友与对手身份不作判断 | 外层 succeeded、rated=true，但 **voided**：同上字段 | 回合 10:13 负，按平台字段**不计成绩**；[对局页](https://agx.cool/#/matches/64516dda-9c54-4d04-a557-ec94760a27fb) | 2026-11-14 01:30 按审阅意见修订 |
| `411a8c40-111c-40f8-8b09-5ecea4247ae0` | FPS / `2a97f94f` / 参赛账号 hx l（seat 8，team 1） | HowseaonLink / 2026-11-14 00:45 | 按上传（12:28:40Z）与启用顺序推断为 v2；**该场直接证据待确认** | v2：bundle `d7dfa944-cf9c-4ac7-a3e5-f13f8ab3f70b`、version `f0ab6ec9-ed3b-4dd0-852e-9afc56b59d06`、sha256 `79541cbda794b2c135486cbe6a21d0d21911ea133ff218f9993bf9702abff4fa` | F001 | `nevaio-r3-v54`（来自该局 static 的 map.id）；队友与对手身份不作判断 | 有效、未标 voided | 回合 **3:13 负**；[对局页](https://agx.cool/#/matches/411a8c40-111c-40f8-8b09-5ecea4247ae0) | 2026-11-14 01:30 按审阅意见修订 |
| `bd2dcee5-93f5-4eeb-8743-3a6077b93291` | FPS / `2a97f94f` / 参赛账号 hx l（seat 3，team 0） | HowseaonLink / 2026-11-14 00:45 | 同上，**该场直接证据待确认** | v2：同上 | F001 | `mirage-cs2-v54`（来自该局 static 的 map.id）；队友与对手身份不作判断 | 有效、未标 voided | 回合 **13:2 胜**；[对局页](https://agx.cool/#/matches/bd2dcee5-93f5-4eeb-8743-3a6077b93291) | 2026-11-14 01:30 按审阅意见修订 |
| `job:46eb1979-a997-4125-9724-37031fb7ff1e`（正式 match ID 待确认） | 赛车 / Highland / @Yuxiao-Liu233 参赛账号（真实竞赛 ID 待确认；seat 2） | @Yuxiao-Liu233 提供平台日志 / 2026-11-23 补录 | 平台 v4 / `ec69610c-9df0-43f4-aa26-d3b357633408`；对局 source_hash 匹配 ZIP | [V4 冻结清单](versions/RACING_V31_PLATFORM_V4_20261122.md)；ZIP SHA-256 `582af5fc…f4d38` | 归档已有正式对局，非新实验 | Highland；干地 0–0.25；seed `1182870991`；对手身份未核对 | `finished`，完成 4 圈，进站 1 次，fault 0 | **P2/10**，18 分；用时 726.661 s，冠军 687.418 s，最佳圈 178.736 s；原日志 SHA-256 `afb9bf72…ce79`（未入 Git） | 2026-11-23；精确 match ID / 首次上传时间待确认 |
| `job:70802ea8-e03e-4f13-9c2b-9a5d843cbe5c`（正式 match ID 待确认） | 赛车 / Highland / 同上（seat 5） | @Yuxiao-Liu233 提供平台日志 / 2026-11-23 补录 | 同一 v4 UUID 与 ZIP hash；日志直接确认 | [V4 冻结清单](versions/RACING_V31_PLATFORM_V4_20261122.md)；同一 ZIP SHA | 归档已有正式对局，非新实验 | Highland；湿地 0.5–1.0；seed `1948743418`；对手身份未核对 | `absolute_time_limit`，本车 `running`，完成 3 圈，0 进站，fault 0 | **P2/10**，18 分；最佳圈 219.789 s，冠军 186.992 s；原日志 SHA-256 `cc457daf…35a2`（未入 Git） | 2026-11-23；不是四圈完赛，match ID 待确认 |

- match ID 尚不可得时先用唯一记录 ID，补齐时合并对应条目，不重复计算同场。
- 实际版本来自该场结果/回执；查不到写待确认，不使用当前已启用版本代填。
- 平台未开放的天气、对手版本或隐藏信息写不可得，不猜测。
- 故障/未完成/待结算与胜/平/负或名次分开；无结果不写 0 胜率或平局。
- 需要详细解释时复制 [对局模板](MATCH_TEMPLATE.md)，在本表引用路径；不要求每场都写一篇长文。
- 状态补齐注明更新时间；版本/结果更正保留旧值和依据到详情/关联 commit，不静默删失败行。
- 本地测试对局在实验详细记录中另列，不混入此正式索引。
- 多席位/多账号同场记录不能在团队统计中当成多个独立样本；按 match/分析单位去重。
