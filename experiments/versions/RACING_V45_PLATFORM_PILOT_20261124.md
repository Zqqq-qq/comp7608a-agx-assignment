# 版本清单：RACING_V45_PLATFORM_PILOT_20261124

## 身份与来源

- 游戏 / 赛事：AGX Formula Racing，多赛道；`rsi-racing-4.4`（据仓库平台契约记录）。
- 日期 / 提出需求：2026-11-24（北京时间）/ @Yuxiao-Liu233；ChatGPT/Codex 实现与检查，成员尚未复核。
- 来源：2026-11-23 提供的 V4.4 `agent_v44.py`，本 PR 冻结副本 `racing/candidates/v45_alltrack_20261124/v44_reference/agent_v44.py`，SHA-256 `37164d116a2cbb5d0e5d8c9766c5234236ed1755a7fc1e38e18e1f3932cfb31c`；来源完整平台 ZIP/提交 commit：**待成员确认**。
- 候选代码：`racing/candidates/v45_alltrack_20261124/agent.py`，SHA-256 `1961819dc0485c1c401cc10b3e448d972974aaed25b98c0dce0e88b4668fbdf5`；候选源码已固定于完整 Git commit `c78233dce77482110aec1d564c408a602f1a0f7a`（后续记录更新不改变 `agent.py`）。
- 实验：R007；候选仅为 V4.5 谨慎提速试探，详细配置与比较见 `experiments/R007-v45-platform-pilot.md`。

## 完整配置

- 设计：`racing/candidates/v45_alltrack_20261124/design.json`，SHA-256 `e18e31487c5322c206dab4ef431556bde0bfc5ccb8d3514a83972ccfcb6faf0e`，未改变。
- 策略参数：完整常量和实现见 `agent.py` 的 `PARAMS`、`PACE_PILOT`、`CORNER_PILOT`、`TRAFFIC_PILOT`、`V45_LIMITS`、`TRACTION`；不另设隐藏配置。
- 模型：无训练参数、外部 NPZ、随机种子或单独 checkpoint；本次是规则/模型式控制器修改，**非强化学习再训练**。
- 特征：只从官方 `observation` 字段取数；没有额外归一化或模型导出流程。

## 参赛包

- ZIP：`racing/candidates/v45_alltrack_20261124/platform_v45_safe_corner_traffic_READY_20261124.zip`，大小 **7189 B**，SHA-256 `4e50d2d54795daca03061860992aac6e7183e4e904ba7654f919cc6d0caf6e12`。
- 根目录文件：`agent.py`（SHA-256 `1961819dc0485c1c401cc10b3e448d972974aaed25b98c0dce0e88b4668fbdf5`）、`design.json`（SHA-256 `e18e31487c5322c206dab4ef431556bde0bfc5ccb8d3514a83972ccfcb6faf0e`）；无目录项。
- 打包：`zip -X package.zip agent.py design.json`；解包逐字节等于上述源文件，ZIP `testzip()` 无错。

## 验证与平台状态

- 本地：Python 3.12，9/9 unittest、`py_compile`、JSON 语法、ZIP 根目录与字节一致性检查通过。
- 回放：三份 V4.4 平台日志共 70,631 决策，旧版动作与日志一致；V4.5 变更 386 次。只证明旧轨迹上的动作限制，不是闭环 A/B。
- 未运行：V4.5 平台提交、准入、激活、正式新比赛；未跑本地新轨迹仿真；未进行 RL 训练。
- 平台账号、submission ID、version ID、提交事件、逐场索引：**待上传后按平台回执记录**。
- 人工复核：待 @Yuxiao-Liu233 与赛车同组成员审阅；未声称已接受或合并。
