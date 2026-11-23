# 平台资料复核（2026-11-15）

来源：AGX 平台（`https://agx.cool`）的**实际下载字节**与**实际接口返回**。不是网页正文摘录，也不是课程材料。
执行：HowseaonLink（agent 协助下载与核对，成员发布）。方法：文件下载后本地计算字节数与 SHA-256；接口用账号 API key 读取。
边界：本文只是**一次快照**。同一 URL 的字节会变，引用时必须带下载日期与 hash；本文不改写历史记录，只追加新观察，历史记录里的旧 hash 保留。
**证据分层**：凡标注「引自审阅」的结论来自 `@Zqqq-qq` 在 PR #26 的独立核对（他保存了旧包字节），本文不冒充本 agent 独立重验。

## 1. 官方工具包身份（FPS 已变、赛车已变、FPS 最小示例未变）

| 包 | 仓库此前记录 | 2026-11-15 实测 | 结论 |
| --- | --- | --- | --- |
| FPS kit `agx-fps-kit.zip` | 763,453 B / `829210ff…48ee1aac`（`fps/RESOURCES.md`，2026-11-13 快照） | **764,016 B / `98e6d977efcfb2a51683c555c96c7d25061c73531d13effe3c4f77d34297de5c`** | 内容已更新 |
| 赛车 kit `agx-racing-kit.zip` | 4,463,804 B / `8ACFEC64…`（`baselines/README.md`、`racing/BASELINE.md`，2026-11-13 快照） | **4,763,795 B / `653c41811cd11970f73fc21b23c131e68095023c820d9869a8eb24d573332afa`** | 内容已更新（+299,991 B） |
| FPS 最小示例 `fps.example.zip` | 3,017 B / `79541cbda794…`（`baselines/fps/python-agent-v2.zip`） | 3,017 B / `79541cbda794b2c135486cbe6a21d0d21911ea133ff218f9993bf9702abff4fa` | **未变** |

下载地址分别是 `/docs/schema/kits/agx-fps-kit.zip`、`/docs/schema/kits/agx-racing-kit.zip`、`/docs/schema/fps.example.zip`，三者本次均返回 HTTP 200。

### 1.1 FPS kit 逐文件（17 个文件，解压合计 3,242,892 B）

| 文件 | 字节 | SHA-256 前 12 位 | 与既有记录的关系 |
| --- | ---: | --- | --- |
| `README.md` | 9,908 | `7a1c557ced29` | **本次有变化** |
| `SKILL.md` | 2,147 | `8509cd6e5eb2` | **本次有变化** |
| `agent/agent.py` | 9,299 | `fe7f0d71b081` | 与 `baselines/fps/python-agent-v2.zip` 内 `agent.py` **一致**（未变） |
| `calibrate/fit.py` | 5,482 | `75d18f8c467c` | 与赛车 kit 同名文件一致；**本次有变化** |
| `sim/optimize.py` | 8,345 | `4c638bdf5792` | **未变**（引自审阅：旧包同 hash） |
| `tools/pack.py` | 2,834 | `c10e35f9751b` | **未变**（引自审阅） |
| `tools/read_map.py` | 1,495 | `48e491d1b6b6` | **未变**（引自审阅） |
| `data/fps-borgo.mapdata.json` | 128,733 | `8ec6c47cebe5` | 与 `tools/fpslab/data/SOURCES.json` **一致** |
| `data/fps-dust2.mapdata.json` | 1,085,070 | `f5f95917b598` | 同上 |
| `data/fps-mirage.mapdata.json` | 852,402 | `8413d9cbf046` | 同上 |
| `data/fps-molo.mapdata.json` | 135,361 | `33c45a56aaf9` | 同上 |
| `data/fps-nevaio.mapdata.json` | 152,468 | `ad8ed396d20c` | 同上 |
| `data/fps-{borgo,dust2,mirage,molo,nevaio}.mapdata.npz` | 120,093 / 248,904 / 214,166 / 128,479 / 137,706 | `17c0b36fa727` / `d1f81fa2a8ed` / `3bd418a90604` / `124ecd2657b8` / `eec2f81a433c` | NPZ 表示形式 |

**差异范围（引自审阅，2026-11-15）**：`@Zqqq-qq` 用其保存的旧包（763,453 B / `829210ff…48ee1aac`）逐文件比对，本次**仅 `README.md`、`SKILL.md`、`calibrate/fit.py` 三项变化**；`sim/optimize.py`、`tools/pack.py`、`tools/read_map.py` 与全部地图、`agent/agent.py` 均未变。**我这边没有保存旧包字节，因此上面的「未变/有变化」判断以该审阅为来源，不作为本 agent 独立重验结论。**
**结论**：五张地图数据与官方示例策略都没变，已归档的地图 hash 仍然有效。

### 1.2 赛车 kit 逐文件（17 个文件，解压合计 14,376,391 B）——请赛车组核对

我**没有保存 2026-11-13 的旧赛车 kit 字节**，因此下表的「是否新增/变化」只能写「本次包内存在」，增量判断一律**待确认**（需旧包逐文件对比）。

| 文件 | 字节 | SHA-256 前 12 位 | 是否为本次新增 |
| --- | ---: | --- | --- |
| `README.md` | 23,268 | `b578bf829e99` | 本次包内存在；是否变化待确认 |
| `SKILL.md` | 2,157 | `e9f85cf9e2e4` | 本次包内存在；是否变化待确认 |
| `agent/agent.py` | 4,584 | `fec53b35e1d0` | 与旧记录「4,584 B」一致 |
| `agent/design.json` | 824 | `8b6eea2a9a57` | **不是"本版新增"**：`racing/BASELINE.md` 在 2026-11-13 的旧 kit 清单里已列同路径 824 B（引自审阅） |
| `calibrate/fit.py` | 5,482 | `75d18f8c467c` | 与 FPS kit 同名文件一致；是否变化待确认 |
| `calibrate/fit_wet.py` | 7,310 | `b2198fa4c21e` | 本次包内存在；是否新增**待确认** |
| `calibrate/wet-training.sample.jsonl` | 1,115,726 | `b21d7589b179` | 本次包内存在；是否新增**待确认** |
| `data/grade-comparison.svg` | 778,306 | `f2322efd65b1` | 本次包内存在；是否新增**待确认** |
| `data/racing-parkland.mapdata.json` | 2,783,298 | `11ac15e0272d` | 本次包内存在 |
| `data/racing-highland.mapdata.json` | 3,629,173 | `c02f7b571ef8` | 本次包内存在 |
| `data/racing-crossover.mapdata.json` | 3,154,011 | `8262cfc9f6bf` | 本次包内存在 |
| `data/racing-{parkland,highland,crossover}.mapdata.npz` | 839,716 / 1,082,783 / 940,607 | `9ae1304ebeb6` / `75264647c236` / `89e839b71c95` | NPZ 表示形式 |
| `sim/optimize.py` | 4,817 | `4c49091c7782` | 本次包内存在；是否变化待确认 |
| `tools/pack.py` / `tools/read_map.py` | 2,834 / 1,495 | `c10e35f9751b` / `48e491d1b6b6` | 与 FPS kit 一致 |

**边界**：本文只记录包身份与逐文件 hash；赛车 kit 内容变化对赛车策略/基线的意义**由赛车组核对**，本文不作结论、不改赛车 baseline 说明。

## 2. 平台不提供完整引擎/SDK（结论依据是官方指南；OpenAPI 只作补充观察）

**结论依据**：`https://agx.cool/docs/agent/fps.zh.md` 第 1、8、10 节反复写明「平台不提供模拟器或 SDK，仅运行正式对局或评测」，并说明官方 kit 是「数据和分析工具，不是完整模拟器」。这是**文档结论**，不是本文从接口推断的。

**补充观察（有限定）**：`GET https://agx.cool/api/openapi.json` 返回 OpenAPI 3.1.0（`info.title = AGX`，`info.version = 0.1.0`），共 77 个路径；其中**没有** `simulator` / `sdk` / `environment(s)` / `sandbox` / `kits` 命名。

> **限定**：这份 schema **不是完整能力目录** —— 实测返回 HTTP 200 的 `/api/v1/python-submissions/templates/fps` 本身就不在 77 个 paths 里。因此「schema 未列出某名称」或「若干猜测前缀返回 404」**不能证明全平台穷尽**没有该能力。只能表述为：**本次公开 OpenAPI schema 未列出这些端点**。

平台实际提供、且仓库此前没写全的能力（**注意区分通用链路与当前 Python 链路，两者是否等价未验证**）：

| 观察到的端点 | 返回 | 备注 |
| --- | --- | --- |
| `GET /api/v1/games`、`GET /api/v1/games/{game_id}` | 完整 `rules_markdown` + 一份 `example_code`（基线策略源码，JS） | 该示例是 **JS**，本赛项提交链路是 Python |
| `GET /api/v1/competition-templates` | 各赛项模板（含 `round_interval_seconds`） | 本次观测 |
| `GET /api/v1/python-submissions/templates/{game_id}` | 当前运行时 `profile`（含 `profile_digest`） | 不在上述 77 paths 中；本次返回 200 |
| `GET /api/v1/jobs/{job_id}/replay/index`、`/replay/streams/{stream}/chunks/{index}` | 通用分块流式回放 | **通用链路**；当前 FPS 实际下载使用的是 `/api/v1/python-submissions/recordings/{job_id}/{static|events|frames}` |
| `GET /api/v1/jobs/{job_id}/training.jsonl` | 通用导出条目 | **通用链路**；当前 FPS 使用的是 `/api/v1/python-submissions/jobs/{job_id}/training.jsonl?seat=N`；两者是否别名等价**未验证** |

官方 kit 内 `sim/optimize.py` 的文档字符串自述：

> `"Simultaneous 2D move-and-spot game; not a shooting or match simulator."`

即官方只给 **2D 路线/视野搜索示例**，明确不是射击或对局模拟器。

## 3. 轮次间隔：本次观测与课程材料一致

| 证据 | 值 |
| --- | --- |
| `GET /api/v1/competition-templates` 中 FPS 与赛车模板 | `round_interval_seconds = 7200` |
| 实际对局创建时间（同日 `GET /api/v1/matches`） | 2026-11-15 **00:00 / 02:00 / 04:00 UTC** 各一批，间隔 2 小时 |
| 课程讲义 p.7、p.10 | 「every 2 hours」 |

**结论**：本次观测到的排期（2 小时）与课程讲义一致，保留「平台以后可能更新」的边界。
**未核实**：`GET /api/v1/competitions` 的 `match_interval_seconds = 600` 具体调度用途未核实；本文**不推断**它等于或不等同轮次间隔，也不据此新增"资料不一致"的结论。

## 4. `profile_digest`：只记录观测事实（不做时间推断）

观测到的事实：

- 账号 `hx l` 的平台 bundle：#1–#4 的 `profile_digest` 为 `2ab9f9d4…`，#5 为 `5d8ea6fe…`；
- `GET /api/v1/python-submissions/templates/fps` 当前返回的 `profile.profile_digest` 为 `5d8ea6fe791a7ec221aa8f67a3fe18c98e8a6ec19a56b3ed8d593f6a608bca21`，与 #5 相同。

**可以得出的结论**：该字段是**平台运行时 profile 的指纹**，不是 ZIP 内容的哈希，不能用它判断两份包是否相同（版本身份仍以 `bundle_sha256` 与 `version_id` 为准）。

**不能得出的结论**：当前模板值**不能倒推**历史时刻的模板值，也不能证明"#5 上传时 profile 已变更"。历史模板与准入回执未取得，**具体切换时刻与机制待确认**（与 PR #19 的最新表述保持一致）。

## 5. 本人日志导出状态已变化

- 2026-11-14：`GET …/jobs/{job_id}/training.jsonl?seat=N` 两次请求均返回 **504**，当时记录在 `experiments/F001.md` 与 `fps/BASELINE.md`；
- 2026-11-15：同类请求返回 **200**，已成功取得本人 2 场导出（`export_complete.complete = true`）。

历史记录不改写；此处只追加「当前状态已可导出」这一新观察。

## 6. 本次**未复核**的项

- 课程登记入口与精确截止时刻（需课程侧/共享表确认）；
- 报告提交入口、格式、篇幅与独立截止时间；
- 排名分结算口径（N 的统计方式与结算时间）；
- **两个工具包的旧包字节**（我这边未保存，1.1 的 FPS 差异范围引自审阅；1.2 的赛车增量一律待确认）；
- 赛车 kit 内容变化对赛车策略与 baseline 的影响（赛车组核对）；
- 平台 `games/fps` 的 `example_code`（JS）逐行行为，以及它与 `fps.example.zip`（Python）的等价性；
- `/api/v1/jobs/...` 通用链路与 `/api/v1/python-submissions/jobs/...` 当前链路是否别名等价。
