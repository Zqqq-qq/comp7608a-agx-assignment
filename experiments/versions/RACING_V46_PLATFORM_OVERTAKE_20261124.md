# 版本清单：RACING_V46_PLATFORM_OVERTAKE_20261124

## 来源与身份

- 游戏与契约：AGX Formula Racing，`rsi-racing-4.4`；提出者 @Yuxiao-Liu233，ChatGPT/Codex 生成并审计，成员复核待进行。
- 日期：2026-11-24（北京时间）；实验号 R008；GitHub 分支 `racing/v46-wet-overtake-yuxiao`；完整候选源码 commit `c48619e851b8c8d3edabf1f146b5aca19985b909`，后续仅记录更新不改变代理代码；PR 待本分支提出后见仓库 Pull requests。
- 基线 V4.5：`v45_reference/agent_v45.py`，SHA-256 `1961819dc0485c1c401cc10b3e448d972974aaed25b98c0dce0e88b4668fbdf5`；平台 V4.5 ZIP SHA-256 `4e50d2d54795daca03061860992aac6e7183e4e904ba7654f919cc6d0caf6e12`；V4.5 归档 PR #56（独立于本候选）。
- 候选源码：`agent.py`，SHA-256 `db88e0f7db3e33790111910a64524514fef79ec2c7aa19623c5f29bd799be1ca`。

## 完整配置

- 策略参数：全部在 `agent.py` 中的 `PASSING` 与 V4.5 既有常量；没有外部配置、额外 Python 模块、隐藏权重或 NPZ。
- `design.json` 完全未改，SHA-256 `e18e31487c5322c206dab4ef431556bde0bfc5ccb8d3514a83972ccfcb6faf0e`。
- 未训练 ML/RL 模型：训练 seed、dataset、checkpoint、export map 均不适用。

## 实际平台提交包

- 路径：`racing/candidates/v46_wet_overtake_20261124/platform_v46_overtake_experimental_20261124.zip`。
- 大小：9,046 B，SHA-256 `7c42a7ec1579600b51186fb9b3e8a890881688b29eb3c3a87f6b2db02ff8ecbe`。
- 根目录仅 `agent.py`、`design.json`，无子目录；ZIP 解压内容逐字节与本候选源码和设计相同。ZIP 内没有私有数据或日志。

## 验证、缺口、后续

- Python 3.12：9/9 unittest 通过，语法编译、JSON 和 ZIP 字节一致性检查通过。
- V4.5 Highland 正式日志 29,918 次行动零误差复现；V4.6 历史观测动作审计 3,972 次有界新增转向、无打滑状态下干预、其他动作字段 0 差异。局限：**非闭环测试**。
- 未做 AGX 平台上传、准入、启用、真实 V4.6 比赛；无实际提速或安全性结论；提交事件/平台版本/逐场索引待平台回执后补全。
- 复核状态：成员本人和赛车组队友尚未审阅；建议在试验账号先跑新版本。
