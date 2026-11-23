# 赛车平台 V4（内部 V3.1 干地换胎版）—不可变版本清单

> 2026-11-23 补录。此处**平台 v4** 是 @Yuxiao-Liu233 的参赛账号版本序号，不等同于 @QiuQiu-xuan 在另一账号曾使用的“v4”，也不等于此前的内部 V11。

## 代码与平台身份

- GitHub 冻结源码/ZIP commit（完整 SHA）：`cbd1da859bc6d98c102b179708710e81fc4e984a`；基于 `main@7333e0ae78094741e79646a9297cc75283866b18`；本清单在后续提交补录。分支 `racing/v31-dry-pit-platform-v4-yuxiao`；**未合并到 main**。
- ZIP：`racing/candidates/v31_dry_pit_20261122/platform_v31_dry_pit_READY_20261122.zip`；3,635 B；SHA-256 `582af5fca78dba432426bd50b4b3873cd842fa6b373e1801bd1a6070ba0f4d38`。
- ZIP 根目录仅 `agent.py`、`design.json`（无目录、无 NPZ）；两者同目录保留原样源码。
- `agent.py` SHA-256 `7c883a080353ef51f3bf82f89006c47e9e631a781e2ff7b2e660b1c66eee7f59`；`design.json` SHA-256 `e18e31487c5322c206dab4ef431556bde0bfc5ccb8d3514a83972ccfcb6faf0e`。
- 规则版本：`rsi-racing-4.4`（平台训练导出 metadata）。
- 平台 version UUID：`ec69610c-9df0-43f4-aa26-d3b357633408`；平台两场日志中的 `source_hash` 均与以上 ZIP SHA-256 **逐字一致**。
- 平台 bundle UUID、首次上传/准入/启用的精确时间、正式 match ID、计分账号的课程登记映射：**待确认**。不能把导出日期视为上传日期。
- **无训练权重或 RL checkpoint**：模型化的规则/预览控制器，未声称已强化学习训练。
- 基于内部 V11，保留 `heading_gain=2.1`、`yaw_gain=0.55`、`lane_gain=0.95`、`dry_lat_accel=10.2`、`dry_brake_accel=6.4`、`steer_step=0.19` 和车辆设计；唯一策略更新为干地比赛第二圈起持续请求换胎（软→中），确认进站后停止；一旦正赛经历 `track_wetness >= 0.5` 或 `condition=wet`，保存湿赛豁免。准确代码以冻结 commit 为准。

## 实际平台对局（均同一份 V4 参赛 ZIP）

### Highland 干地：P2，有效完成四圈

- 导出 job `46eb1979-a997-4125-9724-37031fb7ff1e`，seed `1182870991`，seat 2；平台版本 UUID/source_hash 同上。
- 赛道长度 6999.367m；正赛 track_wetness `0.0–0.25`，平均约 `0.045`。
- 最终 `position=2`、`status=finished`、`laps=4`、`display_points=18`、`qualifying_position=2`；`pit_stops=1`，软胎 2 圈 + 中胎 2 圈。
- 正赛时间 `726.661s`，比冠军 `687.418s` 慢 `39.243s`；本车最佳单圈 `178.736s`，冠军 `167.007s`；决策 `fault=0`。
- 平台导出原始日志（私有、**不纳入 Git**）SHA-256 `afb9bf727907e0bafde178e097b7fc85536c2b1e5467f1488a47b73d0a59ce79`。

### Highland 湿地：P2，时间上限结算

- 导出 job `70802ea8-e03e-4f13-9c2b-9a5d843cbe5c`，seed `1948743418`，seat 5；版本 UUID/source_hash 同上。
- 正赛 track_wetness `0.5–1.0`，平均约 `0.854`。
- 最终 `position=2`、个人 `status=running`、官方 `outcome.reason=absolute_time_limit`，完成 3 圈、18 分、排位 P3；`pit_stops=0`、软胎 3 圈，未判 DQ，`fault=0`。
- 本车最佳单圈 `219.789s`，冠军 `186.992s`；两车都是时间上限结算，并非两车四圈完成。
- 原始日志 SHA-256 `cc457daf2bbe567d26d52aac80555a54c4b01153c23f3403b0daf3b885da35a2`（不进 Git）。

### 修复来源与因果限制

- 此前内部 V11（平台 v3）Parkland **干地** job `2f88117f-bd9d-45c0-a64b-0b3a41328e6b`：旧源码 `pit_request=False`，3 圈、0 进站、`disqualified`、P10/10，`fault=0`。其他 7 辆正常完赛的赛车都进站换了另一种干胎。这是定位干地双配方漏洞的强证据。
- **新版本干地 Highland P2 与旧版干地 Parkland P10 并非同条件 A/B**；能确认 V4 在给定 Highland 干地比赛成功换胎、有效完赛，不能独立证明新规则在所有赛道万无一失，也不能据此推断评分涨幅。
- 湿地 P2 与干地 P2 是不同天气、seed、对手；最快圈差距说明仍需提速，不能只用名次判断速度。
- 小号有时 P7/P10 是用户口述，**缺相应日志**，未写为可复核证据。

## 静态检查与后续

- `python3 -m py_compile`、9 项自测（原 5 项 + 可独立运行的 4 项）、ZIP 根结构检查通过；先前两份真实日志回放（18,677 + 20,359 条记录）中驾驶动作与旧版逐帧相等，仅干地换胎输出新增请求。这些是**离线协议检查**，不是平台完整仿真。
- 平台上已观察两次 P2；不代表 Parkland/Crossover 或小号场景已验证。
- 后续计划 **V4.1 单独提速实验**，V4 完整源码和 ZIP 保留不动；优先以平台真实比赛的最快圈、完赛/DQ 率和名次作为评估，尚未产生的提升不能预填。
- 本次 GitHub 写入/PR 不触发 AGX 平台上传、启用或报名版本切换；无需新增本次“平台提交事件”。
