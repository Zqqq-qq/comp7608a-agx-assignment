# 赛车组小模型训练方案（2026-11-14）

> 状态：**计划，未运行**。第三方 CUDA 模拟器（gpusim）尚未在 GPU 上编译/验证，本文所有性能、吞吐与可行性均为待验证假设，不是结果。执行人：QiuQiu-xuan（写代码/平台/分析）、Yuxiao-Liu233（GPU 执行）。本方案按 PR #23 的静态评估与 AGX 赛车规则（`rsi-racing-4.4`）整理，待 Yuxiao 审阅可行性后再开工。

## 0. 目标与评分机制

- **平台内展示分**（OpenSkill，决定游戏内名次/对手）：约 `1000 + 40 × (μ − 3σ)`。μ 是实力估计，σ 是系统把握程度；对局少时 σ 大、分数被压低，对局增多后 σ 收敛、分数回到真实水平。
- **刷局基本无效**：上一届坦克、德州对局充分后，「参赛次数与排名分」的相关系数分别约 −0.02、−0.08，≈ 0。最终名次只取决于策略强度，不取决于局数。
- **课程排名分**（AGENTS §5，与平台展示分不同）：`R = 5 + 5 × (N − r) / (N − 1)`，N 为有排名结果的课程队伍数，r 为班级名次；两项相加。
- **结论**：尽早把当前最强版本报上名让 σ 自然收敛，**不追求局数**；把精力花在提升 μ（策略质量）上。每个平台对局既是评测、也是 σ 收敛的机会，二者合一。

## 1. 分工与硬件

| 角色 | 成员 | 负责 |
| --- | --- | --- |
| 车手/模型/平台/分析 | QiuQiu-xuan（无 GPU） | 特征规范、`adapter.py`、训练/评测脚本、`agent.py`(NumPy)、平台上传与对局分析、sim2real、留痕与报告 |
| 设计/轮胎/燃油/进站 + GPU 执行 | Yuxiao-Liu233（4060） | `build.sh`/`selftest`/`bench`、BC 数据生成、训练运行、模型导出、设计/轮胎/燃油/进站参数搜索 |

硬件：RTX 4060 **Laptop** GPU 8GB（笔记本 TGP，功耗/散热受限；非桌面 4060）+ Intel UHD 核显；磁盘已用 846/954 GB，剩余约 108 GB。

**异步交接（不能远程）**：需要 GPU 的活由 QiuQiu 写脚本，Yuxiao 执行并把输出/hash/指标回传；QiuQiu 在无 GPU 环境做静态审阅、写代码、跑平台、分析。

## 2. 仓库已有赛车资产（直接引用）

| 资产 | 用途 |
| --- | --- |
| `baselines/racing/python-agent.zip`（`agent.py` 89,521 B + `design.json` 12 kg + `plan.npz` + `mechanics.npz`） | 官方四文件 starter，规则底座 |
| `racing/BASELINE.md` | 官方 kit / 三条赛道数据入口与 SHA |
| `racing/rl-roadmap.md` | 三层（设计/驾驶/战术）+ 起步清单 |
| 赛车首局基线（PR #12，`experiments/R001.md`，尚未合并进 main） | parkland 第 2 / 435.05 s，官方 starter 未改；对拍锚点 |
| `docs/rl/racing-gpusim-assessment-20261114.md`（PR #23） | 第三方 gpusim 静态结论与 8 个待验证点 |
| PR #2 `racing/pdf_driver.py` | 129 行 PDF 教学基线（60 kg，非平台，仅对照） |

## 3. 平台规则要点（`rsi-racing-4.4`，出处：体育/技术规则文档）

| 项 | 值 |
| --- | --- |
| 赛制 | 10 车；排位 1 圈 + 正赛 4 圈；60 Hz 物理、30 Hz 决策（`DECISION_TICKS=2`） |
| 预算 | 55 CPU 秒/席（init+排位+正赛）；init 2 s、step 0.2 s；墙钟 1140 s；内存 128 MB；源码 4 MiB |
| 进站 | 停车换胎 2.4 s；不加油、不救援 |
| 轮胎 | soft/medium/hard 三种干胎；**干地必须实际使用至少两种干胎**（wet 即 `track_wetness ≥ 0.5` 才豁免） |
| 停滞 | 连续 30 s 窗口沿赛道净前进 <10 m → stalled 退赛 |
| 天气 | dry/damp/wet；`weather` 每拍更新、`forecast` 排位前冻结；`rain_design` 仅赛前雨险 >40% 生效 |
| 超车 | 手动 override/aid；检测间隔 ≤1 s、`brake<0.05`、wetness<0.5；锁定额外回收 0.5 MJ/圈 |
| 动作 | `throttle/brake/steer/ers_mode/aero_mode/override/aid/pit_request/pit_compound` 共 9 字段 |
| 赛道 | parkland 5795.9 m（11 弯，C3/C4/C5，26/26 psi）、highland 6999.5 m（19 弯，C2/C3/C4，28/28 psi）、crossover 5803.3 m（18 弯，C1/C2/C3，28/25 psi）；seed%3 轮换 |

设计书必填并受分站约束（翼角/离地高/悬挂/配重/齿比/刹车/散热/燃油/胎压），含跨字段约束（`748+ballast≥768`、轴荷、齿比步长、`rear−front` 离地高 0–70 mm 等）；任一不合法该席 `init_error` 退赛。

## 4. 版本命名与身份（对齐 FPS 组，PR #19 规范）

格式：`v<主版本>-<首次冻结DDHHMM>`（北京时间，`141015` = 14 日 10:15），首次冻结后不再因 push 改名。

| 用途 | 形式 |
| --- | --- |
| 分支 | `racing/v2-141015` |
| 归档 ZIP | `baselines/racing/python-agent-v2-141015.zip` |
| Git tag | `racing-v2-141015` |

六个身份字段分开记录，不能互相替代：平台自增序号、界面 hash 短标签、version UUID、bundle UUID、完整 ZIP SHA-256、我们的标记。首个自定义候选为 `v2-<DDHHMM>`（官方 starter 已对应平台 v1）。

> 注：`docs/versioning.md` 目前随 PR #19 尚未合并进 main，本方案以 PR #19 为准；该文件合并后以其为权威。

## 5. 技术路线

> **官方 starter 规则底座 → 参数/设计搜索 → 小模型残差（BC→PPO）→ 三层对拍（gpusim / 官方 kit+本人日志 / 平台）**

### 5.1 三层环境

| 层 | 工具 | 作用 | 可信度 |
| --- | --- | --- | --- |
| L1 权威 | 平台正式对局 + 本人 `training.jsonl` | 最终成绩、真实观测/动作 | 最高 |
| L2 参考 | 官方 kit（`calibrate/fit.py`、`fit_wet.py`、`sim/optimize.py`、mapdata） | 标定、地图、近似优化 | 高 |
| L3 快速近似 | 第三方 gpusim（CUDA） | 大规模采样/搜索/RL | 需对拍 |

先用 L1/L2 把 L3 校准到「候选排序大致可信」，再在 L3 大规模搜索/训练，最后回 L1 验证。**不跳过 L1/L2 直接信 L3。**

### 5.2 特征规范（两边同源）

模型不直接吃 gpusim 的 215 维向量，而是吃一份从**官方 observation** 抽出的固定特征向量（定稿为 `feature-spec`），gpusim 适配层也产出同一份。初版约 80 维：

| 分组 | 字段（示例） | 约维数 |
| --- | --- | --- |
| self | speed_mps、n、heading_error、yaw_rate、gear、rpm、fuel_kg、ers_soc_mj、tyre_temp_c[4]、tyre_wear[4]、brake_temp_c[4]、g_lat、g_long、lap、pit_state、pit_stops、position、override_available、aid_available | 30 |
| preview | 前 8 行 ×（curvature、half_width_l、half_width_r、grade） | 32 |
| rivals | 最近 3 辆 ×（gap_m、dn、speed_mps） | 9 |
| weather | track_wetness、air_temp_c、track_temp_c、condition one-hot(3) | 6 |
| 上下文 | phase one-hot(2)、laps_total、track_length_m、compound one-hot(3) | 7 |

缺失字段（如 gpusim 无 forecast/rain_probability）填 0/默认，由规则层处理；模型不学这些。字段顺序、归一化、缺失值在 `feature-spec` 定稿后两边 golden 测试对齐。

### 5.3 小模型

`Linear(80,256) → ReLU → Linear(256,256) → ReLU → Linear(256,3) → tanh`；输出 3 维残差（目标速度 Δ ±5 m/s、转向 Δ ±0.1、刹车 Δ ±0.1），加在规则输出上；约 0.13M 参数；NumPy 推理 <1 ms；异常回退规则。

### 5.4 规则层（底座）

官方 starter 已含 `plan_speed/traffic/choose_pit`。只改参数 + 补：燃油 12→7.5–9 kg（确认 5.0 下限与 4 圈够用）；两种干胎进站（软→中/硬）保证 dry 不取消成绩；wet 判断与进站窗口；override/aid 直道可用时请求；分段能量（ers_mode 0–3）与滑行省油；排位与正赛分开参数。

## 6. 训练流水线

- **BC**：专家 = 参数搜索后的规则车手；D=1 闭环，3 赛道 × 干/湿，9 个脚本对手；只取学习者车 transition，2–5M 条；标签 = 专家动作 − 规则动作的残差；按整场/种子/赛道划分，不随机打散同局帧。
- **PPO**：BC 初始化、规则冻结；D=1（D>1 是预定动作序列，不是闭环 RL）；256–512 世界 × 10 车；`obs2_cuda()` 零拷贝；奖励=进度+名次+完赛−出界/碰撞/停滞/非法惩罚；对手池（官方 starter、参数变体、历史 checkpoint、激进/保守）；域随机化（抓地 ±5%、起步 ±20%、刹车 ±10%、胎温 ±3°C、湿度）；测试奖励漏洞（倒车刷进度、停车保命、不换胎、燃油耗尽、切弯）。
- **导出**：`agent.py` 纯 NumPy + `weights.npz`（`allow_pickle=False`）；无 torch/sim 依赖。

## 7. 四周计划

| 周 | 日期 | QiuQiu（无 GPU） | Yuxiao（4060） | Gate |
| --- | --- | --- | --- | --- |
| W1 | 11/15–11/21 | feature-spec + adapter + eval；下载 `training.jsonl`、`fit.py` 标定；平台确认上传/命名/六字段 | Linux/WSL2 + CUDA 13；`ARCH=native`；selftest PASS；bench(256 世界)；官方 starter 接 gpusim 对拍 R001 | G1：selftest PASS + 量级一致 |
| W2 | 11/22–11/28 | 采集脚本 + `train_bc.py`；核对指标；平台测 1–2 个规则/参数候选；冻结 `v2-<DDHHMM>` | 单变量参数搜索 + 设计搜索；生成 BC 数据 2–5M；跑 train_bc | G2：BC 完赛率 ≥95% 且不输规则 |
| W3 | 11/29–12/5 | `train_ppo.py`/奖励/漏洞测试；平台 A/B 与相关性分析 | 跑 PPO（3 seed、域随机化）；导出 `weights.npz`、测 CPU 延迟 | G3：PPO 稳定优于 BC |
| W4 | 12/6–12/12 | 名次/σ/μ 分析、报告、submissions.csv | 复跑最终候选 | G4：平台稳定前排 |
| 缓冲 | 12/13–12/15 | 交材料/最后提交 | 不临时换架构 | — |

## 8. 磁盘与显存预算（剩余 ~108 GB）

| 项 | 预算 | 做法 |
| --- | --- | --- |
| gpusim 源码 | ~11 MB | 保留，不重复解压 |
| BC 数据 | 2–5M × 80 维 float16 ≈ 0.3–0.8 GB | 只存 float16、只存学习者车、按赛道/种子分区 |
| PPO 中间 | 常驻 <2 GB | on-policy 滚动，不整场落盘 |
| checkpoint | 每版 <10 MB | 3 seed 最终权重 + 配置 |
| 平台日志/回放 | <5 GB | 下载后精简，只留关键 events/static |
| 工作余量 | ≥50 GB | 每周清理中间 rollouts |

显存：gpusim 世界数 256 → 1024（4096 需谨慎，8GB 别跑 100k）；训练 batch 256；笔记本 TGP 低，长任务夜间跑，注意温度。

## 9. 平台对拍与 σ 策略

- 尽早把当前最强版本报上名，参与排期让 σ 收敛、μ 更新；不追求局数。
- 新候选上线前先过 gpusim + kit，再用平台 3–5 局验证优于当前版本才替换；宁可少换、不乱换。
- 每局记录六字段、track、weather、位置、rating(μ/σ) 变化、故障；失败候选尽快下线。

## 10. 风险与止损

| 风险 | 止损 |
| --- | --- |
| gpusim 与平台排序对不上 | 停 RL，只用 kit + 平台少量对拍 |
| 4060 显存/散热不够 | 256 世界起步；夜间跑；不放大 batch |
| 磁盘紧张 | float16 + 周清理；大数据只记 hash/共享路径 |
| 不能远程 | 严格 run-log；每条结论可复跑才记录 |
| BC 不如规则 | 保留规则，继续参数/设计搜索 |
| PPO 不稳定 | 回退 BC，只学速度残差 |
| 第三方包许可不明 | 先确认授权、私有使用、记录 hash、不公开分发 |
| 时间不够 | 保底「规则 + 参数/设计搜索」，模型是加分项 |

## 11. 第一周 checklist（分人）

**QiuQiu**：① 读官方 starter 列可调参数与字段；② 定 `feature-spec`；③ 写 `adapter.py` 与 golden 测试；④ 写 `eval.py`；⑤ 下载本人 `training.jsonl` 跑 `fit.py`；⑥ 平台确认上传/版本命名/六字段记录。

**Yuxiao**：① 装 Linux/WSL2 + CUDA 13，记录 `nvidia-smi`/`nvcc`/OS；② `build.sh`（`ARCH=native`）；③ `selftest.py` PASS；④ `bench_c1.py` 256/1024 世界吞吐与显存；⑤ 官方 starter 接 gpusim 跑 parkland 10 车 4 圈，回传 run-log。

## 12. run-log 模板（每次 GPU 运行填一条）

```text
- 日期/执行人：
- 机器/OS/CUDA/nvcc/nvidia-smi：
- 命令（含 ARCH、NW、seed）：
- 峰值显存 / car-ticks/s / 闭环 transition/s / 合法完赛/s：
- 产物 hash（数据、模型、ZIP）：
- 异常/未决：
- 可否复跑（Yuxiao 确认）：
```
