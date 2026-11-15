> 实验编号：R002。状态：2026-11-15 本地 CPU 参考模型 + 本人 `training.jsonl` 回放；未编译 CUDA、未训练、未提交/切换平台版本。原始训练日志不入库，身份见 `experiments/evidence/R002/SOURCES.md`。
# 赛车 GPU 模拟器 × 最近 10 局真实数据：逐动作对拍报告

日期：2026-11-15。第三方包：`agx_racing_gpusim_20261114(1).tar.gz`，SHA-256 `5FCB6999480EA9F2FF54C5A0A95B3F09D673D25DD8C33F71DE2364E24225CDD0`。
本机无 NVIDIA GPU / `nvcc`，**CUDA 版 `fsim` 未编译、未运行**；以下用 `sim/ref/model.py` 的 CPU 参考模型，输入为 AGX 本人席位的 `training.jsonl` 逐拍动作。

## 1. 真实数据

10 局均包含 `QiuQiu-xuan`；10 份 `training.jsonl` 全部 `export_complete=true`（`agent-tournament.training-export.v2`），rows 与 `seat_calls` 一致：

| 时间 | 赛道 | 席位 | 排位 | 正赛 | 决策行 | 5s 平均/最大位置误差 m | 5s 平均/最大速度误差 m/s | 首次预测/实际出界 s | 全程平均/最大位置误差 m | 预测/实际出界步 |
| --- | --- | ---: | --- | --- | ---: | --- | --- | --- | --- | --- |
| 11-15 08:00Z | highland | 7 | invalid off_track | DNF damage | 290 | 10.8/33.3 | 6.4/11.7 | 6591.4/6591.3 | 34/88 | 89/16 |
| 11-15 06:00Z | crossover | 5 | invalid retired | DNF damage | 353 | 3.5/13.2 | 1.9/7.6 | 70.7/None | 29/88 | 86/0 |
| 11-15 04:00Z | parkland | 2 | 104.23s | P5/523.9s | 19072 | 16.0/42.1 | -6.5/8.9 | 5566.1/None | 1049/3732 | 18226/0 |
| 11-15 02:00Z | highland | 2 | invalid off_track | DNF damage | 221 | 5.8/15.5 | 2.8/6.2 | 6591.4/6591.1 | 10/24 | 29/13 |
| 11-15 00:00Z | parkland | 2 | 105.26s | P5/470.6s | 17502 | 16.1/42.6 | -6.3/8.5 | 5562.3/None | 825/3064 | 17169/0 |
| 11-14 22:00Z | crossover | 3 | invalid retired | DNF damage | 314 | 2.4/7.6 | 0.8/5.3 | 19.2/None | 18/67 | 71/0 |
| 11-14 20:21Z | highland | 3 | invalid off_track | DNF damage | 341 | 6.7/23.6 | 4.5/10.2 | 6591.2/6591.1 | 34/90 | 106/20 |
| 11-14 18:00Z | parkland | 4 | 114.32s | P5/503.0s | 18755 | 14.4/38.3 | -6.6/9.3 | 5590.5/None | 506/1371 | 18157/0 |
| 11-14 16:00Z | crossover | 5 | invalid retired | DNF damage | 354 | 2.5/9.9 | 1.4/6.5 | 70.0/None | 26/78 | 69/0 |
| 11-14 14:00Z | parkland | 3 | 101.14s | P2/495.9s | 18132 | 17.1/46.3 | -6.0/8.2 | 5544.9/None | 688/1767 | 17523/0 |

- 10 局使用**同一份 starter 式设计**（12 kg 燃油、软胎、40 kg 配重、45% 前轴、20/22 翼角、4.1–1.0 齿比、5.4 主减、59% 刹车平衡、0.7 散热、ERS 5）；`check_design` 无违规。
- **6/10 在排位/起跑阶段退赛**：highland 3 局、crossover 3 局；4 局 parkland 完赛（P2、P5、P5、P5）。
- highland 三局均在同一位置出界：**s≈6591.1**（起跑线/终点线前的右弯，曲率约 -0.0609 1/m、半径约 16.4 m、左右半宽 6.39 m），随后 s≈63 再次出界并 `damage` 退赛。三局高度一致，是**起跑/起跑后第一个弯**的问题，不是随机事故。
- crossover 三局排位 `retired`/`damage`，公开 events 无 incident 坐标；需要 frames 或 outcome 细节定位。
- parkland 四局排位 101.14 / 104.23 / 105.26 / 114.32 s；正赛 P2/P5/P5/P5，总时间 495.9–523.9 s；**四局都没有进站**，但正赛末段均 wet（0.5–1.0），靠湿地豁免避免“两种干胎”判罚；干地完赛会有取消成绩风险。

## 2. 逐动作回放方法与结果

- 用每局第一帧 `observation.self` 初始化 `model.py` 的 `State`（位置/朝向/速度/轮胎/燃油/SOC/挡位/转向/离地高/g 值）。
- 每行取 `applied_action`（无则 `action`），按 30 Hz 决策、每次推进 2 个 60 Hz tick；`aid` 并入 `override`，进站/接触/损伤不建模。
- 只比较同一 phase、decision 连续 +2、无 fault 的相邻行；phase 切换时用新 observation 重置。
- 统计前 5 s（150 个决策）和全程的位置/速度误差；出界按该点左右半宽判断。

## 3. 关键发现

1. **highland 起跑弯：模型复现了出界位置。** 三局模型首次预测出界 s=6591.2 / 6591.4 / 6591.4，真实 s=6591.1 / 6591.1 / 6591.3，**误差 <0.3 m**；说明仿真几何+动作能把车带到同一个弯并同样出界。但 5 s 位置误差 5.8–10.8 m、最大 15–33 m，模型出界步数（29–106）多于真实（13–20），定量仍偏大。
2. **parkland：模型纵向明显偏慢。** 默认四局 5 s 平均位置误差 14.4–17.1 m、最大 38–46 m；模型平均慢约 6 m/s。抽查 49fbc：真实 1→2 挡在 decision 3，模型在 decision 5，换挡偏晚是原因之一；但仅调 shift 只能改善约 0.3 m（见 §4.1）。**轴荷/刚度校准后 5 s 均值 2.48 m**；长程回放仍会漂移，不能用于整场圈速/策略判断。
3. **crossover：模型对不上真实退赛。** 前 5 s 位置误差仅 2.35–3.45 m、最大 7.6–13.2 m，且没有出界；全程回放后模型才在 s≈19–70 预测出界，而真实 events 没有 off_track（`retired`/`damage`）。真实原因更可能是接触/损伤，模型没有损伤/接触模型，无法复现。
4. 所有 10 局都能完成数据装载和动作回放，无 NaN/崩溃；说明**数据格式与观测/动作契约基本对得上**，问题在物理保真度与规则建模。

## 4. 本轮校准与边界试验

### 4.1 纵向校准（parkland 前 5 s）

四局 parkland 前 150 个决策，网格搜 `shift_up_thr` × `rpm_max` × `shift_interval_ticks`（48 组）：

| 方案 | 平均位置误差 m | 最大位置误差 m | 平均速度误差 m/s | 最大速度误差 m/s |
| --- | ---: | ---: | ---: | ---: |
| 默认 tune | 15.91 | 46.34 | −6.36 | 9.35 |
| 最优 shift 网格（`rpm_max=13000`） | 15.65 | 46.7 | −6.16 | 9.31 |
| 49fbc 单局：强制使用真实挡位 | 12.39 | 34.39 | −4.19 | 6.22 |
| **轴荷/刚度搜索最优**（`mu_f=mu_r=1.2, k_f=1.1, k_r=0.9`）+ launch=1.6 + 强制挡位 | **2.48** | 14.14 | ~0.01 | 0.21 |

- 仅调 shift 点只能把 5 s 平均误差从 15.91 m 降到 15.65 m，**远未到 ~7 m**。
- 再搜 16 组抓地/牵引参数（`mu_scale` 1.0–1.2 × `mux` 0.9–1.2）：最优 `mu_scale=1.2, mux=0.9` 为 **13.15 m / 48.5 m / −3.31 m/s**，仍远离 ~7 m。
- 再把 `launch_acceleration_limit_g` 从 1.2 提到 1.6（配合 `mu_scale=1.2, mux=1.0, rpm_max=13000`）：最优 **10.91 m / 46.9 m / −1.43 m/s**；继续提高会变成非物理参数，且横向最大值仍在 47 m 量级。
- 强制真实挡位后（`launch=1.6, mu_scale=1.2, mux=1.0, rpm_max=13000`）4 局：**9.57 / 10.48 / 6.78 / 12.82 m，均值 9.91 m**。
- **81 组轴荷/刚度搜索**（`mu_f/mu_r=1.0–1.2` × `k_f/k_r=0.9–1.1`）找到更优组合：**`mu_f=mu_r=1.2, k_f=1.1, k_r=0.9`** + launch=1.6 + 强制挡位，4 局 5 s 为 **1.68 / 2.24 / 1.84 / 4.13 m，均值 2.48 m**，全部进入 7–10 m 目标。
- **连续回放**：同一 tune 的 5–10 s 为 4.72 / 4.82 / 14.76 / 13.50 m，10–15 s 为 23.98 / 16.89 / 51.72 / 6.09 m；**不重锚的连续长程会漂移**。
- **5 s 重锚窗口**（每段用真实 `observation.self` 重置，再回放 5 s）：4 局在 0/5/10 s 三个窗口的均值为 **1.08–6.39 m**，全部 ≤7–10 m；这说明可以按“5 s 短程 + 真实重锚”使用，而不是整场连续回放。
- 结论：**parkland 5 s 重锚窗口纵向 gate 通过（全部 ≤6.4 m）**；整场连续回放仍需分段重锚或更完整模型，端到端 BC/RL 仍不启动。

### 4.2 highland 起跑弯边界

对 3 局 highland 前 5 s，扫描 `steer_scale` 0.4–1.2 × `throttle_scale` 0.4–1.0（20 组）：

- **20 组全部 3/3 仍然出界**，首次出界仍在 s=6591.1–6591.4，max|n| 7.0–7.8 m，超过半宽 6.39 m。
- **结论：仅缩放油门/转向不能避免**；必须改行车线、初始位置或转向逻辑（不是简单“起步慢一点”）。
- **修法（本轮验证）**：加 **-0.2 转向偏置**，持续 15 个决策（约 0.5 s）或起跑窗口 `s>6500 / s<80`，3 局 qualifying 全部不出界，max|n| **5.55–5.88 m**，低于 6.39 m 半宽；race 模型在 s≈6976 先发散，race 的 assist 仍需平台验证。

### 4.3 crossover 退赛原因

3 局 crossover 的 outcome：

| 对局 | 总时间 | 圈数 | 状态 | 胎种 | 进站 | 最快圈 |
| --- | ---: | ---: | --- | --- | ---: | --- |
| 72ebc899 | 10.50 s | 0 | unclassified | soft | 0 | null |
| b4b3f3e0 | 9.183 s | 0 | unclassified | soft | 0 | null |
| 7cb3ab23 | 10.367 s | 0 | unclassified | soft | 0 | null |

- 3 局 **frames**（含全部车状态）显示：退赛点都在 **s=5421.2–5421.5、n=4.53–4.58、v=0、brake=1、status=retired**；该处半宽 6.09–6.12 m，**没有出界**；最近其他车 **25.7–39.0 m**，**不是接触**。
- **结论：撞墙/损伤**（crossover 的墙在 n≈4.5 附近），不是出界、不是接触；模型没有墙/损伤模型，**无法复现**。
- **v4 边距不足**：v4 用 `|n|≤4.0`、增益 0.2，真实 race 动作回放 max|n| 仍 **5.21**（墙约 4.5），可能不够；扫描更强的 `|n|≤3.2`、增益 0.6 可把 max|n| 压到 **3.85**，准备 v5。
- 平台验证前不要宣称已解决；v4 的下一轮结果优先。
- 摘要见 `crossover_frames.json`；原始 frames 不入库。

### 4.4 干地两种干胎兜底

- 已写参考实现 `pit_strategy.py`：dry 正赛 `lap>=2` 且只使用过一种干胎时，请求换另一种干胎；`pit_request` 持续 true；wet（≥0.5）豁免；换完两种后停止请求。
- 6 个单元测试全部通过：

```text
python -m unittest discover -s _racing_sim_validation -p "test_pit_strategy.py" -v
Ran 6 tests ... OK
```

- 尚未接入用户策略/平台，只是可复用的兜底逻辑。

### 4.5 highland 起跑辅助（已实现）

- 新增 `start_assist.py`：`HighlandStartAssist` 在 highland 第 0 圈、qualifying/race、`s>6500` 或 `s<80` 时给 `steer -0.2`，其他赛道/圈/位置不动。
- `test_start_assist.py` 5 个单测 + `test_pit_strategy.py` 6 个单测，共 **11 个测试全部通过**。
- 尚未接入用户策略/平台；race 阶段模型在 s≈6976 先发散，race 的 assist 需要平台验证。

## 5. 结论（更新）

- **可用**：highland 起跑弯的定性复现、crossover/parkland 前 5 s 的短程趋势、赛道几何/设计装载。
- **highland 起跑修复已有候选**：-0.2 转向偏置（15 个决策/起跑窗口）让 3 局 qualifying 全部不出界；race 仍需平台验证。
- **crossover 原因已确定**：3 局都在 s≈5421.2–5421.5、n≈4.53–4.58、v=0、brake=1 撞墙/损伤；无出界、无接触；修法候选是 `s≈5350–5450` 保持 `|n|≤4.0`。
- **纵向 practical gate**：4 局 5 s 均值 **2.48 m**；按 5 s 重锚窗口，0/5/10 s 各段均值 **1.08–6.39 m**，全部进入 7–10 m；连续 5–10 s 不重锚仍 4.72–14.76 m。
- **Gate 状态（可执行口径）**：G1 highland qualifying 不出界 = pass；G2 parkland 5 s 重锚窗口全部 ≤10 m = pass；G3 crossover 原因+候选修法 = 诊断 pass，平台未验证；G4 pit 兜底 = pass。**端到端 BC/RL 仍不启动**（整场连续漂移），但可以开始“规则+参数搜索 + 5 s 窗口评估”的候选筛选。
- parkland 四局无进站但末段 wet；干地必须接入 `pit_strategy.py` 的兜底进站。

## 6. 下一步（更新）

1. **highland 起跑**：把 `start_assist.py` 接入候选，平台先验 qualifying；race 模型在 s≈6976 发散，必须平台 A/B，不能只信 sim。
2. **crossover 墙**：在候选里加 `s≈5350–5450` 的 `|n|≤4.0` 横向边距，平台验证是否避免 s≈5421 撞墙；这是当前最直接的 DNF 修法。
3. **纵向**：按 5 s 重锚窗口已全部 ≤6.4 m；下一步解决不重锚的连续漂移（轮胎温度/长程状态/分段重锚策略），不能只用前 5 s 的 tune 跑整场。
4. **parkland**：把 `pit_strategy.py` 接入候选；干地两种干胎兜底，湿战可继续无进站。
5. **训练**：先做规则+参数搜索（无需 BC/RL），用平台 A/B 验证；只有 sim2real 相关性稳定后，再做小模型 BC/RL。

## 7. 文件

- `matches_summary.json`、`matches.csv`、`validation_results.json`：10 局摘要与设计/赛道检查。
- `replay_early.json`：前 5 s 回放误差。
- `replay_results.json`：全程回放与首次出界位置。
- `calibration_results.json`、`calibration_grip.json`、`calibration_grip2.json`、`calibration_launch.json`、`calibration_force_gear.json`、`calibration_axle.json`、`holdout_axle.json`、`holdout_reanchor.json`：shift/抓地/launch/轴荷/连续与 5 s 重锚校准。
- `highland_boundary.json`、`highland_control_scan.json`：起跑边界与转向偏置扫描。
- `crossover_frames.json`：3 局 frames 的撞墙/损伤摘要（原始 frames 不入库）。
- `crossover_margin_scan.json`：crossover 横向阈值/增益扫描（v4 4.0/0.2 vs 更强 3.2/0.6）。
- `pit_strategy.py`、`test_pit_strategy.py`：干地两种干胎兜底与 6 个单测。
- `start_assist.py`、`test_start_assist.py`：highland 起跑转向偏置与 5 个单测。
- `SOURCES.md`：原始 `training.jsonl` 的 hash/大小/来源，原始日志不入库。
- `<match_id>/training.jsonl`：本人席位逐拍 observation/action（本地保留，含 `export_complete`）。
- `<match_id>/static.jsonl`、`events.jsonl`：公开录像（本地保留）。
- 回放/校准脚本：本地保留；证据以 JSON/CSV 与报告为准。
