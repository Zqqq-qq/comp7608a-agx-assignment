# FPS 本地强化学习环境（RL on the local FPS Lab）

用仓库的 FPS Lab（`tools/fpslab`，PR #25）作为仿真环境，训练**单席位**策略；仿真在 CPU 跑，
模型更新在 GPU。本文只描述本地近似实验，**不是 AGX 平台结果，也不是参赛包**。

## 1. 依赖与边界

| 项 | 说明 |
| --- | --- |
| 仿真 | `tools/fpslab`（PR #25 合并后路径为 `tools/fpslab`；本目录代码通过 `FPSLAB_ROOT` 之外的相对路径定位，未合并时需自行调整） |
| Python | 3.12 + `numpy` |
| 训练框架 | `torch 2.11.0+cu128`（本地环境，**不进入参赛包**） |
| 硬件（本机验证） | RTX 5060 Ti（sm_120）、i5-13400F（10 核 16 线程）、32 GB |
| 观测 | 平台快照字段对齐的 56 维 + 目标方向/可开火 4 维 + 记忆 5 维 = **65 维** |
| 动作 | 4 连续（前后/左右/转向/俯仰）+ 3 开关（开火/下蹲/换弹）+ 2 分类（use / 武器槽） |
| 边界 | 仿真与平台在判定层、对手层不同；本地提升**不能**当作平台提升；不含任何平台私有数据 |

## 2. 文件

| 文件 | 作用 |
| --- | --- |
| `fps_env.py` | `reset/step` 单席位环境；奖励；显式记忆；决斗/2v2/site5v5 课程摆位；`PPOAgent`（用检查点当 NPC） |
| `policy_net.py` | 策略网络（63→256→256 主干 + 4 个头），CPU 推理与 GPU 训练共用同一份代码 |
| `train_ppo.py` | PPO 训练循环：多进程采集 + GPU 更新；支持 `--npc-pool "ppo:...,baseline,official-v2"` |
| `parallel_collect.py` | 只做采集的吞吐测量/数据收集 |
| `eval_stage.py` | 在指定课程阶段对比"脚本策略 vs 训练后策略" |
| `diagnose_policy.py` | 诊断：可见步占比、开火步占比、路径长度、伤害 |
| `fps_features.py` | 观测编码/动作解码（与平台字段对齐） |
| `collect_bc.py`、`bc_train.py` | 行为克隆基线（可选路径，用于给移动能力预热） |

## 3. 快速开始

```bash
# 单进程采集吞吐
python parallel_collect.py --workers 14 --seconds 30 --win-target 3 --live 45

# 决斗课程训练（12 进程采集 + GPU 更新）
python train_ppo.py --updates 20 --workers 12 --episodes-per-worker 10 \
    --curriculum duel --out ppo_duel.pt

# 用训练好的检查点当 NPC 继续训练下一级
python train_ppo.py --updates 20 --workers 12 --episodes-per-worker 8 \
    --curriculum 2v2 --npc-pool "ppo:pool/ppo_duel.pt,baseline,official-v2" --out ppo_2v2.pt

# 对照评估
python eval_stage.py 2v2 ppo_2v2.pt "ppo:pool/ppo_duel.pt,baseline,official-v2"
```

## 4. 奖励设计

| 项 | 权重 | 依据 |
| --- | ---: | --- |
| 造成伤害 | +0.010 / HP | OpenAI Five 的奖励表把"英雄生命值"作为主要稠密项 |
| 受到伤害 | −0.005 / HP | 同上，取一半避免过度保守 |
| 击杀 | +1.0 | ViZDoom 默认场景击杀奖励远大于其它项 |
| 阵亡 | −1.0 | ViZDoom 用每 tick 负奖励推动速战，这里用一次性惩罚更稳 |
| 回合胜 / 负 | ±2.0 | 终局稀疏奖励 |
| 距离势能 | 0.005 / m，γ=0.995 | potential-based shaping（Ng et al. 1999），形式上不改变最优策略 |
| 空枪开火 | −0.0005 / 决策 | 弹药纪律：没有可见目标时不开火 |

## 5. 已得到的结果

| 阶段 | 训练量 | 对照（各 20 局） |
| --- | --- | --- |
| 决斗（6 m） | 40 轮 / 约 23.5 万步 | **训练后 20 胜 0 负**；击杀 1.00/局、阵亡 0.00/局；脚本 0.00 / 1.00 |
| 2v2（6 m 摆位） | 20 轮 / 约 23 万步 | 训练后击杀 1.00/局、阵亡 0.35/局、K/D 2.86；脚本 0.00 / 1.00 |

详细曲线、失败案例与边界见 [`experiments/F003.md`](../../experiments/F003.md)。

## 6. 已知问题（写在这里避免误读）

1. **稀疏接触**：完整 5v5 地图上学员整场看不到敌人（`visible` 占比 0.00%），从零训练学不出任何行为。
2. **奖励被利用**：2v2 阶段训练后可见步占比只有 20.3%（脚本 100%），说明它学会"避开视线"而不是"主动接敌"。
3. **NPC 池单薄**：目前只有内置脚本、官方 v2、以及本目录训练出的检查点；对手多样性有限。
4. **检查点不入库**：模型文件可由上述命令复现，仓库只保留代码与训练日志。

## 7. 参考

- ViZDoom 默认场景奖励：<https://vizdoom.farama.org/environments/default/>
- OpenAI Five 奖励权重表（第三方整理）：<https://hci.iwr.uni-heidelberg.de/system/files/private/downloads/1058784497/steven_kollortz_openai5_report.pdf>
- Jaderberg et al., *Human-level performance in 3D multiplayer games with population-based reinforcement learning*, Science 2019（FTW 的内部奖励相对权重）
- Ng, Harada, Russell, *Policy invariance under reward transformations*, 1999（potential-based shaping）

## 8. 行为克隆（BC）与分层策略

### 8.1 BC 数据采集与训练

```bash
# 采 200 万条 (观测, 动作) 对：老师 = official-v2 / baseline，两个阵营都录
python bc_collect.py --target 2000000 --workers 12 --teachers "official-v2,baseline" --out bc2m.npz
# GPU 训练（8 epoch 约 10 秒）
python bc_train.py --data bc2m.npz --epochs 8 --batch 8192 --out bc2m.pt
```

实测：50 万 → val NLL 0.70；200 万 → −1.15。导航指标（最近到达点位距离）47.2 m → **36.4 m**，
下包动作 0 → **72** 次；但开火率仍只有 0.3%（老师的开火率本来就低）。

### 8.2 分层策略

`hiero.py`：`visible` 非空时用战斗网络（从零训练的决斗检查点），否则用 BC 导航网络。

```bash
python eval_hiero.py     # 对比 scripted / BC / 决斗 PPO / 分层
```

结果：完整 5v5 里可见步占比只有 0.2%，战斗分支几乎不生效；下包完成为 0。
详见 [experiments/F003.md](../../experiments/F003.md) 第 10 节。

### 8.3 已知负迁移

用 BC 权重初始化 PPO 后，决斗课程 **0 击杀、value loss 发散**；从零训练同一课程反而 20 轮
达到 97 击杀 / 23 阵亡。原因：BC 学到"几乎不开火"，PPO 难以恢复。结论：导航与战斗分开训练、
运行时组合，不要把两者塞进同一个初始化。
