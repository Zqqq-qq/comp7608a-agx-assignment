# 赛车 V11 平台候选：不可变版本清单

## 身份与来源

- 本组口头历史名称：**V11 preview pilot**。此前已实际用于平台对局；第一次平台上传/冻结的精确时间不可得。**不把内部 V11 误写为平台 v11**；本次为补录与 GitHub 归档，日期 2026-11-21（UTC+08:00）。
- 项目/规则：AGX Racing，`rsi-racing-4.4`（两份 `training.jsonl` 的 `rules_version`）。
- 用户/交接：@Yuxiao-Liu233 提供平台结果并要求归档；ChatGPT 协助开发、校验、分析及 GitHub 写入，**待组员审阅**。
- 官方参考 ZIP：`baselines/racing/python-agent.zip`，SHA-256 `1029b9b56fde85e26ff4b0305a575c988d7897eae30936434985caf9c91a7c26`（既有仓库清单）；V11 驾驶代码为新编写的纯标准库控制器，未复用其 Parkland 专属 `plan.npz`。
- GitHub 代码与 ZIP 固定提交（**完整 SHA**）：`aa88b649bb5a90b876dba673351ea775f09ab5b2`；基于 main 的 `7333e0ae78094741e79646a9297cc75283866b18`。该代码/ZIP 作为独立文件加入新分支，无后续本地 dirty 覆盖。版本清单本身在后续提交补录。
- PR：本次归档 PR（见分支 `racing/v11-preview-archive-yuxiao`），不直接合并 `main`。
- 实验编号：**未分配**。这是此前已发生的探索性平台比赛与候选归档，不伪称预注册 R 实验；未来正式调参试验需另领用未占用编号。

## 完整配置和控制逻辑

- 控制策略：公开 observation 的 `self`、`preview.rows`、`weather`、`rivals`；道路曲率预览、车道偏移/航向角/yaw 反馈、湿度依赖速度与制动包络，以及基本 ERS/空气动力学控制。只用动作回调公开数据，不使用全知回放信息。
- V11 源码：`racing/candidates/v11_preview_20261121/agent.py`，SHA-256 `b457fbab89685b8944446aedd837aacc689e360c4fa9f83e1ac200e753c591e8`。
- 车辆设计：同目录 `design.json`，SHA-256 `e18e31487c5322c206dab4ef431556bde0bfc5ccb8d3514a83972ccfcb6faf0e`；完整字节已包含在 ZIP 内。
- 训练：**无**。不是 PPO/SAC/BC/RL 训练出的模型，无权重文件、数据划分、checkpoint 或特征归一化文件；这些字段不适用。
- 源码完整显式参数（唯一权威以源码为准）：
  - `heading_gain=2.1`，`yaw_gain=0.55`，`lane_gain=0.95`
  - `dry_lat_accel=10.2`，`dry_brake_accel=6.4`，`steer_step=0.19`
  - `WHEELBASE_M=3.4`，`STEER_MAX_RAD=0.3`
- 设计参数以提交的 `design.json` 完整内容为准，未经额外改写。

## 实际已被平台使用的 ZIP

- 归档文件：`racing/candidates/v11_preview_20261121/platform_v11_preview_pilot_20261121.zip`（**3278 B**）。
- 完整 SHA-256：`381c4ae9a1086657adaebb380f85e1b35fda60253fce76e450ce96841c913bed`。
- ZIP 根条目仅 `agent.py`（6642 B，SHA-256 `b457fbab89685b8944446aedd837aacc689e360c4fa9f83e1ac200e753c591e8`）、`design.json`（676 B，SHA-256 `e18e31487c5322c206dab4ef431556bde0bfc5ccb8d3514a83972ccfcb6faf0e`）；无目录成员、无 NPZ。
- 源码与 ZIP 内的 `agent.py` / `design.json` 经逐字节比较一致；ZIP CRC 检查通过。
- 平台 version UUID：`7ddc947a-f628-4219-b76c-32cc575f6bfa`；两场元数据 `source_hash` 都与上面的 ZIP SHA-256 完全一致。
- 平台显示 vN 自增序号、bundle UUID、上传/通过/启用的精确时间：**待确认**；没有回执，不推断。

## 已执行的检查与正式比赛（分别记录）

- 本地静态：`python3 -m py_compile agent.py` 成功；用标准库 `zipfile.ZipFile.testzip()` 和内容清单检查通过。
- 真实平台 observation 离线回放，仅**动作格式/数值/非同时加速制动检查**：Highland 30,396 帧、Parkland 20,359 帧，全部通过（脚本 `test_platform_trace.py`；复现时须提供原始 `training.jsonl`）。离线回放不证明新的闭环赛况。
- 本地 GPU 物理四圈闭环评估：**未运行 V11**。
- **正式平台 Highland**：export job `13d1bd06-197e-4850-bef0-a89f52be11fd`，seed `1828641718`，seat 6，规则 `rsi-racing-4.4`；最终 P1/10、25 分、3 圈，个人状态 `running`，官方结束 `absolute_time_limit`，最快圈 223.698s，排位 P2，`fault=0`。
- **正式平台 Parkland**：export job `c0daf285-cfa8-43b3-be57-ea175eefdda3`，seed `1140018477`，seat 2；最终 P5/10、10 分、3 圈（冠军 4 圈），状态 `finished`，结束 `all_terminal`，最快圈 177.405s，排位 P6，`fault=0`。
- 原始日志的完整文件 SHA-256（未纳入 Git，用户提供并保存）：
  - `training-13d1bd06-197e-4850-bef0-a89f52be11fd.jsonl`: `03641de779e161f08a578a3017df8461e8cd7dee92741bf07e7d0606c3985801`（约 97 MB）
  - `training-c0daf285-cfa8-43b3-be57-ea175eefdda3.jsonl`: `6830d8298830e5bca8c6f43bf520dd58e1ce88b8445533fa3ebbaadebb0a1168`（约 65 MB）
- match UUID、平台结果 URL 与比赛计分账号：**待确认**；本次索引以 export job ID 作为替代键，未来取得后追加映射，不重复计算。
- `experiments/MATCHES.md` 已增加两条**补录**记录；未取得首次上传回执，不新增虚构 `experiments/submissions.csv` / `SUBMISSION_EVENTS.md` 事件。

## 解释、核对与缺口

- 现有两场属于不同赛道、不同天气、不同对手/种子，不能直接作为同条件 V10 vs V11 因果 A/B。
- Highland P1 主要体现存活及对手淘汰优势；其他对手最快圈为 174.768s，V11 为 223.698s。
- Parkland V11 177.405s 比冠军 104.191s 慢约 70%；下一版应研究弯道过度减速/湿地抓地预测，但不可牺牲现有稳定版本。
- 对局结论来源：用户实际提供的两份完整 AGX `training.jsonl` 的 metadata/outcome/决策记录；独立平台结果页尚待补齐。
- 此次 GitHub 推送并不意味着新平台上传或被启用；成员复核和比赛计分账号身份均待确认。
