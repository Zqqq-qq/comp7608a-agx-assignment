# FPS 平台接口与数据用途（实测汇总）

- 日期：2026-11-15
- 作者：HowseaonLink（agent 协助取数与统计；成员核对后发布）
- 赛项/运行时：`rsi-fps-5.5` / `python-agent-v1`，账号 `hx l`
- 范围：**只记录实测到的字段、范围与权限边界**；不推断平台内部实现，不把本地近似的规则写成平台规则。

## 1. 结论摘要

1. 平台每 **0.05 秒（20 Hz）**给每个席位一份 observation，你必须返回一个 action dict；接口只有 `init(context)` / `act(observation)`。
2. **"有没有敌人"不是你的代码判断的**：`observation.visible` 是服务端过滤后的结果，被墙/烟/视野角/距离挡住的敌人**完全不出现**，连坐标都没有。
3. 平台**不提供"最后已知位置"**，所以需要记忆的策略必须自己维护状态。
4. 平台实际执行过的 action 字段共 **26 个**（本人 71,779 条决策实测并集），见第 4 节。
5. 五类数据分工不同：`static` 是场地，`events` 是奖励与事件真值，`frames` 是全知状态轨迹，`training.jsonl` 是本人 (state, action) 演示，agent 包是对手实体。
6. 权限边界：`events` / `static` / `frames` 公开；`training.jsonl` **只有本人席位**可导（他人席位实测 404）；agent 包与版本仅本人可见。

## 2. 证据来源与方法

| 项 | 来源 | 样本量 |
| --- | --- | --- |
| observation 字段并集 | 本人导出 `training.jsonl`，`GET /api/v1/python-submissions/jobs/{job_id}/training.jsonl?seat=N` | 46,142 + 25,637 = **71,779** 条决策 |
| action 字段并集与范围 | 同上，取 `applied_action`（引擎实际执行值） | 71,779 条 |
| 权限边界 | 同一场 `eef12662-…`：本人 `seat=2` → 200；他人 `seat=7` → 404「对局不存在或无权访问」 | 1 组对照 |
| 公开数据可用性 | `GET /api/v1/python-submissions/recordings/{match_id}/{static|events|frames}` | 多场，含排行榜靠前账号的对局 |
| 官方接口示例 | `agx-fps-kit.zip` 内 `agent/agent.py`（9,299 B / `fe7f0d71b081…`）与 `sim/optimize.py` | 2 个文件 |
| 本地一致性与判定对照 | 仓库 `tools/fpslab`（PR #25 分支）——**本地近似实现，不是平台代码** | 46,142 条决策对拍 |

## 3. 平台给什么：observation

### 3.1 顶层字段（30 个，实测并集）

```
rules_version, seat, team, side, role, match_tick, round_index, round_tick, phase,
phase_remaining_ticks, round_wins, alive_by_team, attack_team, period, overtime_number,
win_target, buy_deadline_tick, loss_level,
me, visible, teammates, sounds, heard, bomb, world_items, messages, receipts,
map_id, static_schema_hash, map
```

注意：`map` **只在第一帧出现**（静态几何，体积大），之后必须自己缓存。

### 3.2 `me`（41 个字段）

```
x, y, z, yaw, pitch, vx, vy, vz, hp, armor, helmet, cash, alive, crouch,
active_slot, weapons, blind_ticks, switch_until, carrying_bomb, has_kit,
ammo, reload, recoil, stamina, lean_offset, ads_progress, sprinting, grounded,
slots, throwables, pickup_ready_tick, throw_ready, throwable_kinds, weapon_status,
walk, quiet, duck, zoom_level, ladder_id, movement_mode, shot_ready
```

其中 `weapons[]` 每把枪包含：`id, ammo, reserve, shot_ready, reload_until, recoil_pitch, recoil_yaw, shots, last_shot, item_id, aim_punch{index,pitch,yaw,velPitch,velYaw,viewPitch,viewYaw}, inaccuracy, trigger_state, reload_state`。

### 3.3 `visible` / `teammates` / `sounds` / `bomb`

| 字段 | 结构 | 说明 |
| --- | --- | --- |
| `visible` | 每项 11 个字段：`seat, team, x, y, z, yaw, pitch, crouch, lean, parts, weapon` | **只含引擎判定"你确实看得见"的敌人** |
| `teammates` | `seat, alive, cash, zone, equipment` | 只有自己队 |
| `sounds` | `type, direction, distance_band` | **没有坐标**；方向只有 `left/right/center/unknown`，远近只有 `near(<8m)/mid(<20m)/far/unknown` |
| `bomb` | 基础 `state, fuse_end_tick`；进攻方或能看见炸弹时再加 `id, carrier, site, position`（实测 6 个）；**安包者本人**额外多 `plant_progress`（实测，2d236000 出现）；拆包者应另有 `defuse_progress` / `defuse_duration`（本样本未出现） | 见 3.4 的门控 |

`parts` 是**看得见的身体部位**（`head` / `chest` / `abdomen` 的子集）。只要有一个部位通过全部判定，该敌人就会出现在 `visible` 里——所以"只露头"的敌人会以 `["head"]` 出现。

### 3.4 可见性与炸弹位置是"门控"的

本地近似实现里有四道门（**这是 FPS Lab 的实现，不是平台代码**，平台真实判定只在服务端）：

```python
存活 / 未被闪盲 → 距离 ≤ view_range → 方位角在 FOV 内 →
俯仰角在 FOV 内 → 几何遮挡（射线） → 烟雾遮挡
```

任何一道不过，该敌人**不会**进入 `visible`。

炸弹位置的门控（本地实现，与实测行为一致）：

```python
if p['team'] == attack_team or position_visible:
    bomb['position'] = pos
```

实测验证：防守方 `bomb.state == "unknown"` 的 **13,264 条**决策中，带 `position` 的是 **0 条**；进攻方 **25,958 条**全部带 `position`。

### 3.5 平台不给的三件事

1. **看不见的敌人的坐标**——连近似值都没有。
2. **`last_seen` / 最后已知位置**——要记忆就必须策略自己存（例如记下"上次看到 seat 7 在 (x,y)，距今 N 拍"）。
3. **烟雾位置**——observation 里没有烟雾实体；只能从 `sounds` 的 `smoke_bloom` 之类事件间接推断（本地实现里声音用事件类型表达，**未被平台文档确认**）。

## 4. 需要返回什么：action

### 4.1 实测字段（26 个，取自 71,779 条 `applied_action`）

| 字段 | 类型 | 实测范围 / 取值 | 说明 |
| --- | --- | --- | --- |
| `move_forward` | number | 实测 [-0.75, 0.75] | 前后移动意图 |
| `move_right` | number | 实测 [-0.80, 0.80] | 左右移动意图 |
| `yaw_rate` | number | [-1, 1] | 横向转向速率（不是角度） |
| `pitch_rate` | number | 实测 [-0.54, 0.70]，合法上限 1 | 纵向转向速率 |
| `weapon_slot` | number | 实测 {0, 1} | 0 主武器 / 1 副武器 / 2 刀 |
| `fire` | boolean | false/true | 开火（需自己对好准星） |
| `fire_secondary` | boolean | false | 副开火 |
| `reload` | boolean | false/true | 换弹 |
| `crouch` / `duck` | boolean | false/true | 下蹲 |
| `walk` | boolean | false/true | 静步 |
| `sprint` | boolean | false | 冲刺 |
| `jump` | boolean | false/true | 跳 |
| `ads` | boolean | false | 开镜 |
| `zoom_level` | number | 0 | 镜头倍率 |
| `climb` | number | 0 | 攀爬 |
| `use` | string | `none` / `plant` | 交互（另有 `defuse` / `pickup`，本样本未出现） |
| `buy` | string | `none` / `ak47` / `armor` / `helmet` … | 购买 |
| `drop` | string | `none` | 丢弃 |
| `pickup_id` | null/string | `null` | 拾取目标 |
| `refund_item_id` | null/string | `null` | 退款 |
| `ladder` | string | `none` | 梯子 |
| `throw` | string | `none` | 投掷物 |
| `throw_state` | string | `idle` | 投掷状态 |
| `throw_mode` | string | `full` | 投掷方式 |
| `signal` | number | 0 | 信号 |

> 边界：以上是**本账号实际用过的字段**。`message`（发消息）等字段在样本中未出现，是否存在、格式如何**未实测确认**。

### 4.2 三条硬规则（来自官方示例 `agent/agent.py` 与动作 schema）

1. **开火必须自己对角度**：示例用 `abs(yaw) < 0.04 and abs(pitch) < 0.04`（约 2.3°）判断"对上了"。平台不提供自动瞄准。
2. **移动、朝向、交互是彼此独立的字段**：同一个决策可以一边横移、一边转向、一边开火。示例在交火时只设朝向与开火、不设移动，于是站定——这是策略选择，不是接口限制。
3. **合法范围外会被拒**：数值字段必须在 [-1, 1]，布尔必须是 bool，枚举必须在允许集合内；非法动作计 `fault`。

## 5. 五类数据分别干什么

| 数据 | 内容 | 拿它干什么 | 边界 |
| --- | --- | --- | --- |
| `static` | 地图几何：碰撞三角网格、`bounds`、包点、出生点、掩体轮廓、可走表面候选 | 搭本地环境的地基（墙/楼板/包点） | 只有场地，无行为 |
| `events` | 稀疏事件流：`fire/hit/kill/plant_start/plant_complete/defuse_start/buy/cash/drop/throw/detonate/round_end/match_end/audio…` | **奖励来源**（击杀、伤害、下包、回合胜负）；弹道真值（`fire.from/to`） | 不是状态流 |
| `frames` | 每 3 tick（0.05 s）**全部 10 人**的完整状态：位置/速度/朝向/HP/护甲/武器/弹药/`shot_ready`/蹲走/`blind_until` | 验证本地物理；反推动作标签；奖励塑形；评估 | **全知（裁判视角）**，不能直接当观测 |
| `training.jsonl` | 每决策：`observation` + `action` + `applied_action` + `fault` | **唯一现成的 (state, action) 演示数据**；验证本地 observation 是否与平台一致 | **仅本人席位** |
| agent 包 | 提交的 ZIP（`agent.py` + 权重 NPZ） | 对手实体 / 自对弈 | 仅本人可见 |

### 5.1 两个实测到的对齐关系

1. **`frames` 与决策 1:1 对齐**：决策间隔 3 tick（0.05 s），`frames` 也按 3 tick 采一帧（实测 `tick` 为 0, 3, 6…）。所以第 i 帧可以直接对应第 i 个决策。
2. **`events` 的 `views` 字段带席位级裁剪**：同一条事件，不同席位收到的内容不同。

```json
"views": {"4": true,
          "6": {"type":"fire","event_id":"…:57","to":[…],"pellet":0}}
```

上例：第 4 席（开火者）拿到完整事件；第 6 席只拿到弹着点，不知道从哪打来。
**这是"谁当时知道什么"的现成素材**；但该字段的完整语义**未在平台文档中确认**，此处只记录观测到的结构。

## 6. 权限边界（实测）

| 请求 | 结果 |
| --- | --- |
| 本人对局的本人席位 `training.jsonl?seat=2` | 200 |
| 同一场他人席位 `training.jsonl?seat=7` | **404「对局不存在或无权访问」** |
| `recordings/{match_id}/events` | 200（公开） |
| `recordings/{match_id}/static` | 200（公开） |
| `recordings/{match_id}/frames` | 200/206（公开，gzip，支持 Range） |
| `agents/{agent_id}/bundles` | 仅确认可查本人；`matches.participants` 不暴露他人 `agent_id`，**无法定位他人 agent** |

结论：**他人的行为可读（events/frames），他人的决策日志与代码不可读。**

## 7. 与本地 FPS Lab 的字段对拍

把 46,142 条真实快照的字段与 `tools/fpslab` 的输出逐层比对：

| 层 | 平台有、Lab 没有 | Lab 有、平台快照未出现 |
| --- | --- | --- |
| 顶层 | 无 | 无 |
| `me` | 无 | `seat`（平台放在顶层） |
| `visible` | 无 | 无 |
| `teammates` | 无 | 无 |
| `sounds` | 无 | 无 |
| `bomb` | 无 | `plant_progress` / `defuse_progress` / `defuse_duration`（仅安包者/拆包者本人出现） |

**字段层面基本一致；但字段一致只说明"接口对得上"，不代表物理与判定与平台一致**（见第 9 节）。

## 8. 对训练与 RL 的含义

1. **环境必须自建**：五类数据都不含状态转移函数。官方 `sim/optimize.py` 自述"不是射击或对局模拟器"，只有 2D 遮挡 + 四邻接移动，缺 FOV/视距/烟雾/伤害/经济/声音。
2. **奖励可以从 `events` 直接构造**：`kill`、`hit.hp_damage`、`plant_complete`、`round_end.round_winner` 都是现成字段。
3. **对手池只能自造**：官方示例（`baselines/fps/python-agent-v2.zip`）、本仓库 v3.1（分支 `fps/v31-141105`）、FPS Lab 内置脚本策略；他人代码不可得。
4. **记忆必须自己做**：平台不给 `last_seen`，需要循环网络或显式记忆特征（上次位置 + 距今拍数）。
5. **合规边界**：`frames` 是全知数据，只能用于校准/评估；用全知回放生成策略输入或标签属灰区，需谨慎并注明。

## 9. 未核实与边界

- 第 3.4 节的可见性判定链来自**本地近似实现**，平台真实判定只在服务端，本文只能通过 `visible` 的观测结果间接验证。
- `sounds` 的产生/衰减/遮挡规则同样是本地实现；平台只保证字段存在。
- `events.views` 的完整语义未确认。
- 是否存在本人之外的合法导出途径（如组队共享、教师视角）未核实。
- 排行榜靠前账号的公开 `events`/`frames` 可读，但其策略与日志不可得；结论不能由"名次高"直接推出"策略更强"（同组内实测：近似同一份策略的评级期胜率可从 26.7% 到 50%）。
- 本文不含他人账号名与个人信息。

## 10. 引用

- 平台文档：[FPS 开发指南](https://agx.cool/docs/agent/fps.zh.md)（observation / action 契约）
- 官方工具包：`agx-fps-kit.zip` → `agent/agent.py`、`sim/optimize.py`、`tools/pack.py`、`tools/read_map.py`、`calibrate/fit.py`
- 工具包身份与差异：[PR #26 平台资料复核](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/26)（文档 `docs/platform-resync-20261115.md`，**该 PR 合并后才在仓库路径可用**）
- 本地近似实现：[PR #25 FPS Lab](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/25)（`tools/fpslab`，**该 PR 合并后才在仓库路径可用**）
- 本人对局记录：[PR #27 留痕补录](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/27)（含 F002 与逐场索引，**该 PR 合并后才在仓库路径可用**）
- 取数接口：`GET /api/v1/python-submissions/recordings/{match_id}/{static|events|frames}`、`GET /api/v1/python-submissions/jobs/{job_id}/training.jsonl?seat=N`
