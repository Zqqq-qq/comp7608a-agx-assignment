# 赛车 V4.8 平台实验候选版本清单

- 日期：2026-11-24
- 冻结版本：`v48-241847`（首次冻结：2026-11-24 18:47，北京时间）。
- 状态：**候选未提交平台，未通过平台准入/闭环验证，未合并 main**
- 作者发起与问题背景：@Yuxiao-Liu233 追加新 V4.6 平台实战日志，希望更大胆地优化直线速度和超车；ChatGPT/Codex 协助实现、测试和归档。
- 冻结基线：V4.7 源码（PR #58），叠加的新方案为 V4.8；其上一版本 V4.6（PR #57）的真实平台日志可以精确复现。
- 候选源码 commit / Draft PR：60e0ca228c3436c27e8806ce7cac5f46cf43d7d4；[Draft PR #59](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/59)，尚未合并。
- 候选包：`racing/candidates/v48_straight_pass_20261124/platform_v48_straight_pass_experimental_20261124.zip`
- 文件构成：ZIP 根目录 `agent.py` 与 `design.json`，无目录条目、原始日志、外部库或训练权重。
- 候选 ZIP 大小：**11,971 B**。
- 候选 ZIP SHA-256：`13cb58d245741d73b01c4303617f6bfa57034f82eff69a20af7313e0d0bd2579`。
- `agent.py` SHA-256：`03963a4ee603f63a291a365786427f355363df6db870b68da0dffcefc6826770`；`design.json` SHA-256：`e18e31487c5322c206dab4ef431556bde0bfc5ccb8d3514a83972ccfcb6faf0e`。
- 平台提交账号与版本 ID：**无**（此次没有使用平台写操作）。
- 平台实战成绩：**无**；本文 R010 所有新旧动作差异均是旧观察的反事实计算。
- 回归验证：8 项 V4.8 单测；3 份历史平台日志共 72,960 条动作，旧模型准确重播、保护状态审计；见 `experiments/R010-v48-straight-pass.md`。
- 平台后续：非主账号先验收 Parkland/Crossover/Highland，保留版本回滚能力，成员审阅后再讨论是否正式启用。
