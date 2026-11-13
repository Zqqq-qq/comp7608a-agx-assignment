# AGENTS.md

本文件面向所有在本仓库内工作的 AI 代理（DSH、Codex、Claude Code、Cursor 等）。
范围：整个仓库。与 [CONTRIBUTING.md](CONTRIBUTING.md) 冲突时，以本文件为准；与平台/课程要求冲突时，按第 2 节的事实来源规则处理。

## 1. 仓库是什么

- 香港大学 COMP7608A《Large Language Model》课程作业的**五人小组协作仓库**，两个赛项：Formula Racing 与 Tactical FPS。
- **现状（2026-11-12）**：只有文档、模板和表头，**没有任何可运行策略**；`racing/` 与 `fps/` 下没有 `agent.py`。
- 本仓库**不是游戏 SDK**，也不包含平台运行时。平台示例、本地 SDK、依赖都需要从 AGX 下载，且**尚未验证**。
- 仓库为 private，仅小组成员可见。

## 2. 事实来源（按适用范围分）

不设一条全局优先级，不同问题归不同来源：

| 问题 | 以谁为准 |
| --- | --- |
| 课程要求：评分、组队登记、截止时间、报告格式与提交入口 | 最新正式课程公告 / 讲义 `Assignment_Instructions.pdf`（2026-11-12，26 页） |
| 游戏接口、准入、运行规则、包体限制、`rules_version` | 对应赛事当前的平台文档与配置 |
| 仓库内部约定 | [CONTRIBUTING.md](CONTRIBUTING.md) 与本文件 |
| 课堂笔记、聊天记录 | 二手材料，只作线索 |

规则：

- 引用参数时**必须标注出处**（讲义页码、平台页面路径或接口字段），例如“讲义 p.25”“`rules_version: rsi-fps-5.5`”。
- **跨范围冲突**（例如课程与平台说法不一致）保留差异并写进 [docs/rules.md](docs/rules.md#待核实)，向助教或课程公告确认，不要自行取舍、不要静默覆盖。
- 无法确认的数字一律进「待核实」，**不要猜、不要凑**。

## 3. 绝对禁止

1. **编造证据**：实验结果、排名、平台 version ID、日志、回放、运行时间，一律不得虚构。没跑过就写「未运行」。
2. **把计划写成已完成**：本地测试 ≠ 上传通过 ≠ 已启用 ≠ 有排名结果。四种状态分开写。
3. **提交敏感信息**：令牌、密码、`.env`、密钥、含他人个人信息的文件。
4. **用全知数据写策略**：回放摄像机视角包含代理看不到的信息，策略只能使用合法 observation。
5. **直接推 `main`**，或改写他人提交历史、伪造作者身份。
6. **把整个仓库压成参赛 ZIP**：报告、CSV、`.git`、PDF、回放都不属于参赛包。
7. **用历史 JS `{"source": ...}` 接口提交 Python**，当前只走 `python-agent-v1` 链路。
8. **未经至少一位其他成员 Approve 自行合并 PR**。

## 4. 关键时间（北京时间 UTC+8）

| 事项 | 时间 |
| --- | --- |
| 组队登记 | 2026-11-12 至 2026-11-14（一队一行，确认 grading account；精确截止时刻待核实） |
| 课程比赛 | 2026-11-15 至 2026-12-15 23:59:59 |
| 报告提交 | 入口、格式、篇幅、独立截止时间**待核实** |

## 5. 评分结构（证据要对得上分数）

| 部分 | 分值 | 靠什么拿分 |
| --- | --- | --- |
| 策略与实现 | 20 | 赛车 / FPS 的设计与代码，能解释决策逻辑 |
| 迭代与 AI 使用 | 40 | 实验编号、对照、真实结果、失败案例、AI 建议的采纳与拒绝 |
| 结果与反思 | 10 | 区分本地评估 / 线上评级 / 班级名次，写清局限 |
| 团队合作 | 10 | 多作者提交、PR 审阅、[贡献日志](docs/contributions.md) |
| 排名 | 20 | 两项各 5 分保底 + 最多 5 分名次 |

排名分：`R = 5 + 5 × (N − r) / (N − 1)`（N ≥ 2 为有排名结果的课程队伍数，r 为班级名次）；无结果 0 分，N = 1 得 10 分，并列取平均名次，两项相加后 half-up 保留两位小数。

## 6. 参赛包硬约束

共同入口：ZIP **根目录**必须有 `agent.py`；允许辅助 `.py`、根 `design.json`、数值 `.npz`；权重只能 `numpy.load(..., allow_pickle=False)`；**禁止** pickle、wheel、原生库、venv、requirements。下表为文档值，实际以下载到的 SDK 中 `agx_agent` 的限制为准（SDK 版本记入第 10 节）。

| 项 | 赛车（`rsi-racing-4.4`） | FPS（`rsi-fps-5.5`） |
| --- | --- | --- |
| 必交 | `agent.py` + 完整 `design.json`（`formula-v4-design-1`） | `agent.py` |
| 来源示例 | 官方 starter 是**四文件配套**：`agent.py`、`design.json`、`plan.npz`、`mechanics.npz`；基于 starter 改造时漏传 NPZ 会在初始化阶段失败 | 本赛省略 `design.json` 或传 `{}` |
| 源码 | 合计 1 MiB，单文件 256 KiB | 合计 1 MiB，单文件 256 KiB |
| 包体 | 64 MiB，解包 128 MiB，≤ 64 个文件 | 64 MiB，解包 128 MiB，≤ 64 个文件 |
| 额外 | 单本 design 4096 B；带 `rain_design` 时外层 JSON 8320 B；JSON 深度 32 | 运行预算 64 CPU 秒/席（含 init），init 2 s，回调 50 ms |

自己写的策略不一定依赖 starter 的两份 NPZ，是否携带取决于实现；**只要基于 starter 改造，就按四文件一起打包**。

## 7. 工作流

- 分支：`racing/<topic>`、`fps/<topic>`、`docs/<topic>`；开工前同步 `main`。
- 每个改动走 PR，PR 模板要求填实验编号、基线/候选 commit、验证条件；**合并前必须由至少一位其他成员审阅并 Approve，且合并人不能是本 PR 作者；未获 Approve 不得合并。**
- 实验：复制 [experiments/TEMPLATE.md](experiments/TEMPLATE.md)，编号 `R001` / `F001` 递增，选定的原始结果放 `experiments/evidence/<编号>/`，并在 [experiments/index.csv](experiments/index.csv) 加一行。
- 平台提交：每条记录一行，按 `uploaded → validated(passed) → activated（Use this version in competition）→ ranked（已结算）` 四态填写 [experiments/submissions.csv](experiments/submissions.csv)，不要合并列。
- AI 使用：**不逐次登记**。只在三类节点写进 [docs/ai-use.md](docs/ai-use.md)：① 影响策略的算法或参数建议；② 报告里要引用的分析或结论；③ 被拒绝或验证失败的 AI 建议。补全代码、格式化、查语法不记；目标是攒够 2–3 个「建议 → 判断 → 实验验证」的完整案例。
- 贡献：完成的判断和工作写进 [docs/contributions.md](docs/contributions.md#贡献日志) 的贡献日志，关联 PR 或实验编号。
- 新提交起用中文主题，写清「改了什么、为什么、怎么验证」；历史提交是英文主题，不要求改写。

## 8. 目录职责

| 路径 | 放什么 | 不放什么 |
| --- | --- | --- |
| `racing/` | 赛车策略、完整设计、验证过的运行说明 | 平台示例原件、回放大文件 |
| `fps/` | FPS 策略与验证过的运行说明 | 同上 |
| `experiments/` | 实验记录、索引、选定证据 | 全量日志、未整理的大文件 |
| `report/` | 报告提纲与成文 | 未经验证的结果 |
| `docs/` | 规则、入门、AI 使用、贡献记录 | 参赛包内容 |
| `docs/course/` | 课程下发原件（如讲义 PDF），标注「教师材料，勿外传」 | 与课程无关的私人文件 |

## 9. 平台资料（可检索的原文）

- 赛车入门：<https://agx.cool/docs/racing-starter.zh.md>
- FPS 开发指南：<https://agx.cool/docs/agent/fps.zh.md>
- 页面版入口：<https://agx.cool/#/docs/racing-starter>、<https://agx.cool/#/competitions>
- 平台是单页应用，直接抓 HTML 拿不到正文；要读正文用上面的 `.md` 地址。

## 10. 当前待核实

- **比赛轮次间隔**：讲义 p.7、p.10 写「every 2 hours」；`GET https://agx.cool/api/v1/competitions`（2026-11-12 查询）返回赛车 `1eb91364-950b-5725-aa4b-3501b16860ec`（`rsi-racing-4.4`）与 FPS `2a97f94f-816a-52b7-b4b8-5925db160245`（`rsi-fps-5.5`），两者 `match_interval_seconds` 均为 `600`。该字段是否等同课程排期**尚未确认**，保留差异，以比赛页面实际排期为准。
- **组员**：仓库现有 5 个有写权限的账号——`Zqqq-qq`（owner/admin）、`HowseaonLink`、`QiuQiu-xuan`、`Jun040504`、`Yuxiao-Liu233`（write）；5 个 GitHub 账号已齐。**GitHub 加入状态与课程共享表登记状态要分别核实**，不能用仓库人数判断课程登记是否完成。
- **课程登记**：共享表入口与精确截止时刻（第 4 节目前只有日期）。
- **排名结算**：排名分公式中的 N（有排名结果的课程队伍数）由谁统计、何时结算。
- **SDK**：本地 SDK 版本、依赖、运行命令，以及 SDK 内 `limits.py` 是否与文档一致（下载并跑通后才能写进 `racing/` 或 `fps/` 的 README）。
- **报告**：提交入口、格式、篇幅、语言与独立截止时间。
- **计分账号**：与五人课程小组、游戏内五人队伍的对应关系。

## 11. 改动前自检

- [ ] 我引用的每个平台数字都有出处吗？
- [ ] 我有没有把「未运行」写成结果？
- [ ] 我改的文件属于任务范围吗？有没有顺手改无关文件？
- [ ] 我有没有把令牌、大文件、课件原件误提交？
- [ ] 我新增的实验是否已进 `index.csv`？这次有没有值得进报告的 AI 判断，有就记 `ai-use.md`？
- [ ] 如果不确定，我是否把它写进了「待核实」而不是自己补全？
