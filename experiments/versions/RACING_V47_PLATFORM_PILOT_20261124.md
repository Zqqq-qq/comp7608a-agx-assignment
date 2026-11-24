# Racing V4.7 实验候选不可变版本清单

## 来源与身份

- 游戏/合同：Formula Racing，旧平台日志 `rsi-racing-4.4`。
- 记录人：Yuxiao-Liu233（成员提交与判断）；ChatGPT/Codex（实现/分析协助）。
- 首次冻结：2026-11-24 18:03（北京时间 UTC+8），**本组标记 `v47-241803`**。
- 冻结 V4.6 来源：PR #57、代码 SHA-256
  `db88e0f7db3e33790111910a64524514fef79ec2c7aa19623c5f29bd799be1ca`；
  对照复制文件 `v46_reference/agent_v46.py`，与该代码字节一致。
- 早期 V4.5 源 hash：`4e50d2d54795daca03061860992aac6e7183e4e904ba7654f919cc6d0caf6e12`；
  冻结对照 `v46_reference/agent_v45.py`。
- 本候选 `agent.py` SHA-256：
  `277b7b43cbe7fc1e84b3b3f8825974b45059de0c5f42cc1eb95a8186eccc7f6c`。
- 候选源码 commit：**8edc929577df3c9eaa75786dd6b471672c87e7fe**；[Draft PR #58](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/58)，尚未合并。
- 实验 R009：详见 `experiments/R009-v47-solo-pace.md`。

## 完整配置及来源

- 唯一 deploy 源码：`racing/candidates/v47_solo_pace_20261124/agent.py`。
- 车辆设计原样沿用 V4.6/V4.5：`design.json`，SHA-256
  `e18e31487c5322c206dab4ef431556bde0bfc5ccb8d3514a83972ccfcb6faf0e`。
- 纯规则/数值控制器，**没有训练过程、NPZ、模型 checkpoint、权重或随机种子**。
- 增量参数在 `agent.py` 的 `SOLO_PACE` 常量中完整保存；冻结
  V4.6 其余所有常量、转向和超车策略均不变。设计/策略不读取外部配置。

## 实际包

- 代码源：`racing/candidates/v47_solo_pace_20261124/agent.py`。
- 平台 ZIP：`racing/candidates/v47_solo_pace_20261124/platform_v47_solo_pace_experimental_20261124.zip`。
- 字节数：**10,237 B**，SHA-256：
  `3658943b7d15a36a3da19b39ee17dec4008e259f6c3661882b1a90c653023535`。
- ZIP 根目录：`agent.py`、`design.json`，没有目录成员、任何第三方依赖或权重。
- 打包：`python3 -m zipfile -c ZIP agent.py design.json`，确认 ZIP 内
  两份文件与已保存源码逐字节一致（CRC PASS）。

## 本地审计与平台状态

- 运行环境：Python 3.12.14，标准库；对齐旧平台观测合同 `rsi-racing-4.4`。
- 8/8 单元测试、`py_compile`、ZIP CRC/路径/源码内容校验通过。
- 两份 V4.5 真实日志合计 47,914 步：冻结 V4.5 重放相对原日志
  **0 mismatch**；V4.7 vs V4.6 改纵向 2,746 步，仅在受保护条件外。
- **平台 ZIP 未提交；准入未执行；版本 UUID / bundle UUID 均不可得；
  从未启用；V4.7 比赛/排名未取得。**
- 成员人工审阅：**待 QiuQiu-xuan 确认**；未获得任何 Approve。
- 完整实验、局限及回放命令见 `experiments/R009-v47-solo-pace.md`。
