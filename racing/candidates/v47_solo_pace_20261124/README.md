# Racing V4.7：全赛道基础圈速试验候选

> **实验候选；尚未在 AGX 平台上传、准入或比赛。** 离线动作对拍不是
> 真实赛车场景的闭环安全证明，也不提供预计名次。V4.6 超车本身仍未完成
> 平台闭环验证。此策略未训练神经网络/强化学习模型。

## 目标

V4.5 在 2026-11-24 Crossover 旧日志中，排位 P10/10、正赛 P8/10；
排位没有 `rivals`，说明仅优化正赛超车不足以处理基础圈速问题。
在此背景下，从冻结 V4.6 代码**只增加纵向速度释放**，测试如下假设：

1. 中缓弯、路宽、稳定时允许不超过 `1.8 m/s` 的额外目标速度。
2. 前 90m 近直且 ~105m 以外有弯时，轻微推迟 V4.6 的预判制动。
3. 强制相对**冻结 V4.6 的最终动作**每步增油门 ≤`0.10`、
   释放刹车 ≤`0.035`，保留转向、ERS、空气动力、进站、轮胎与车辆设计。

前车限速、打滑、靠边、较大 yaw/heading、极湿状态均保持冻结 V4.6
动作；上述参数是实验增益上限，不是已验证的物理抓地力估计。

## 文件

- `agent.py`：**独立单文件** V4.7 控制器；没有相对导入、第三方依赖或权重。
- `design.json`：与 V4.5/V4.6 完全一致的车辆设计。
- `platform_v47_solo_pace_experimental_20261124.zip`：唯一可上传的试验包；
  根目录仅有 `agent.py` 和 `design.json`，**不可将整目录上传**。
- `v46_reference/agent_v46.py` / `v46_reference/agent_v45.py`：离线冻结对照，
  不进入平台 ZIP。
- `test_v47.py`：8 项动作契约与安全条件测试。
- `audit_platform_logs.py`：真实旧日志上的离线反事实动作对拍。

## 本地检查

在本目录：

```bash
python3 -m unittest -v test_v47.py
python3 -m py_compile agent.py test_v47.py audit_platform_logs.py
python3 -m zipfile -l platform_v47_solo_pace_experimental_20261124.zip
```

数据日志没有放进 Git。获得合法授权并下载自己席位的旧日志后可执行：

```bash
python3 audit_platform_logs.py /path/to/v45_crossover.jsonl /path/to/v45_highland.jsonl
```

完整数据与局限见 `experiments/R009-v47-solo-pace.md`。

## 平台 A/B 建议

1. 首先由赛车组检查保护条件、目标速度增加与 ZIP 格式；此 PR 保持 Draft。
2. 在**获准的测试/计分账号**上先完成准入核验，再依据平台许可安排
   V4.6 vs V4.7。不要自行推定多账号或共享账号是获准的。
3. 优先看 Crossover 干地：排位圈速、刹车发生区域、四圈完成、
   赛道外/碰撞/退赛。随后覆盖 Parkland、Highland 及湿地。
4. 若新策略导致任何越界或滑移明显变差，回滚到已证实稳定的旧版；
   未取得同条件或足够多场比赛前，不宣称它更快。

本版与 V4.6 的唯一策略差异是纵向动作；V4.6 的主动超车**保持不变**。
