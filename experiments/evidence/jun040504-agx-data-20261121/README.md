# Jun040504 · AGX FPS 比赛数据归档

本次 API 清单快照：**2026-11-21T23:15:05.967436+08:00**。覆盖本人 FPS agent 的 **62 场已结束对局**，62 份训练导出全部通过完整性校验；事件与 static 记录各 62 份，共 **1,968,100 条决策观测**。原始训练约 **5.91 GiB**，62 个压缩归档合计 **277.69 MiB**。

原始日志按仓库 [AGENTS 第 7A 节](../../../AGENTS.md) 和 [留痕规范](../../../docs/recordkeeping.md) 存为私有 GitHub 附件；本分支只放索引、小型结果与校验记录。**仅归档与组内查看，不合并 main，不启用自动合并。** 本次不上传策略、不修改 AGX 报名或参赛版本，也不运行新比赛/仿真，不为历史补录创建虚构 F 编号。

## 下载

[打开数据归档附件页](https://github.com/Zqqq-qq/comp7608a-agx-assignment/releases/tag/untagged-3c2d32d9da756ccc8c02)。这是同一私有仓库的**草稿归档**，仓库有写权限的组员登录后可查看。归档 release ID：`453790684`，target：`fps/jun040504-agx-data-20261121`。不是策略版本 tag，不宣称策略已进入 main。

每个 `agx-<match-id>.zip` 内有该 match ID 文件夹，包含：

- `training.jsonl.gz`：本人实际 observation/action 原始导出，解压后的字节保持不变；不混入本地仿真数据。
- `events.jsonl.gz`、`static.jsonl.gz`：该场可取得的事件与 static 记录。
- `match.json`：比赛状态、比分、本人席位/队伍与结果页；清单不附带对手昵称或私人资料。
- `verification.json`：原始字节/决策负载哈希、行数、平台完成尾记录及组件身份。

这些 ZIP 是**比赛数据档案**，不能当作 agent 参赛 ZIP 上传。

## 索引

- [逐场 CSV](matches.csv)：时间、地图、本人 seat/team、实际平台 version UUID、比分、观测行数与附件身份。
- [完整机器可读清单](manifest.json)：逐场证据、原导出元数据、所有哈希和 GitHub asset ID。
- [平台版本分组](versions.csv)：按原始 `version_id` 与 `source_hash` 分组，未擅自映射为当前 V7 或其他本地别名。
- [附件清单](assets.csv)、[附件 SHA-256](SHA256SUMS)、[采集范围与方法](acquisition.json)。
- [全组逐场索引](../../MATCHES.md)：追加本人记录，保留其他成员历史内容。

地图分布（取本人训练 observation 的 map_id）：{"borgo-r3-v54": 18, "dust2-cs2-v54": 17, "mirage-cs2-v54": 11, "nevaio-r3-v54": 10, "molo-r3-v54": 6}。

## 核验与边界

`agent-tournament.training-export.v2` 首行的 `complete:false` 是流式导出的头部状态；完整性按末尾 `export_complete.complete=true`，并独立核对 `rows`、`raw_bytes` 和决策原始行 SHA-256。本次 62/62 均满足；另保留整个解压文件 SHA-256，不能把两种哈希混用。GitHub 返回的附件 SHA-256 和尺寸亦全部与本地一致。

`export_source_hash` 是平台导出原字段，**不直接宣称它就是 ZIP hash**；本地版本与包映射、精确启用时间没有证据的仍待确认。原 `version_id` 是每场自己的实际使用身份，未用当前启用版本回填。

`round_score_own_first` 由 `result.round_wins` 按本人 team 排序；`score_outcome` 仅由该比分派生。`succeeded` 是比赛任务状态，不代表本人无 fault；详情单独保留可见的本人 fault 事件，未见事件也不推断没有故障。本次不据此新增课程有效排名、评级有效性或策略提升结论。

事件/static 不带训练导出那样的完整性尾记录，因此只核对可下载响应、GZIP CRC 与字节身份，不宣称已独立证明平台回放语义完整。数据仅供授权的赛后分析；正式策略仍只能使用合法 observation。

## 本地独立校验

下载上述 62 个 ZIP 到同一目录，然后执行（Python 标准库，无额外依赖）：

```bash
python3 verify_archives.py --manifest manifest.json --archives /path/to/downloaded-archives
```

脚本逐场验证 ZIP CRC、附件 SHA-256、三个 GZIP 解压组件的 SHA-256，并重新核对训练完成记录、行数、原始字节数与负载哈希。不会执行训练日志中的任何代码或动作。

## 补录与协作

整理日期：2026-11-22T01:02:31.616407+08:00；原比赛时间与本次补录时间分别保留。本次记录的是数据同步，不是新实验；原有实验关联、课程 grading account 与精确启用时刻待成员核对。失败/短日志同样归档，没有只挑胜局。

FPS 同组审阅对象：@Zqqq-qq、@HowseaonLink。请求核对索引、文件可访问性和数据完整性；尚未代填任何成员“已审阅”或“同意”。
