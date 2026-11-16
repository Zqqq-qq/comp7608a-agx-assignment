# V3.2 最近五场平台反馈：证据与复算

详见 [复盘正文](../../F004-v32-platform-feedback-20261116.md)。`summary.json` 为五场全量重算摘要，`followup-probes.json` 为合法观察定位。165658 条本人决策均通过严格训练导出解析，20 份原件逐份记录 hash；所有五场 source_hash 与冻结 V3.2 ZIP 相同。没有模型训练或策略代码变更。

## 原件保管与获取

- 账号：Zqqq-qq；仅本人 training 导出，另含每场公开 events/static/frames。四份新训练导出由本人已登录 AGX 的“对局详情→下载我的日志”取得；0c9e61dc 使用今天较早已验证的原件，复制后 hash 一致，不冒称重新导出。
- 本机受限根目录：`/Users/sschy/Documents/Codex/AGX-data-archive/Zqqq-qq/2026-11-16-v32-feedback`（0700）。含 `selected.json`、match-list.json 采集快照、matches/<完整ID>/ 四类原件/下载状态/训练校验、versions/AGX-FPS-V3.2.zip、当次官方指南。
- 原件不入 Git；本机路径不是组员可直接下载的远程链接，尚无本批异地备份。需要复核时由 Zqqq-qq 通过约定的受限方式转交同 hash 原件；同伴不能直接导出别人的 training。公开三份可从各 match 页面下载按钮取得。
- `summary.json` 的 files 保留相对原件路径、大小、完整 SHA-256；version UUID 来自每场本人 metadata，不是用当前启用版反填。公开帧只做完整 gzip/JSON 解码，未声称官方物理对拍。
- 解析器使用 PR #25 head `d486629a34ae4c200f264fbdb5b31c15e6cd1e70` 的 `tools/fpslab/fpslab/training.py`；实际文件 SHA-256 记录于 summary.json。其校验包括结构、席位绑定和决策原字节完整性，不是 metadata 的密码学认证，也不单独证明比赛健康。

## 复算（Python 3.11+，标准库）

先取得上述受限原件和对应版本解析器。仓库根运行：

```sh
python3 experiments/evidence/F004-v32-platform-20261116/analyze.py \
  --archive /path/to/2026-11-16-v32-feedback \
  --validator-file /path/to/pr25/tools/fpslab/fpslab/training.py \
  --out /tmp/v32-summary.json
python3 experiments/evidence/F004-v32-platform-20261116/followup_probes.py \
  --archive /path/to/2026-11-16-v32-feedback \
  --out /tmp/v32-followup.json
```

两脚本只读原始 JSONL，不抓网络、不读令牌、不运行 agent、不训练。analyze.py 会在本机每场目录写 training-validation.json；--out 请用新路径，不覆盖原始导出。followup_probes.py 在主校验通过后使用相同文件，其输入 hash 需与 summary 对齐。报告生成时间/路径可不同，统计量应一致。

- fire 请求来自 action；实际 fire/hit/HP伤害来自公开事件。hit/fire 不是已核验的逐发命中率。kill.attackers 包含助攻，本次单列 kills_in_attackers；主击杀用 kill_reward.killer。12:00 场分别为 11 次参与击杀、9 次主击杀，与界面 9/18/2 一致。
- fire 按本席最近合法观察、同回合、0–2 tick 对齐；距离为最近可见敌人的水平距离，速度是观察时刻，不是全知目标/精确射击瞬间。
- 拆包机会是当前候选的 3D距离<2.6m、时间余量>5/10s+0.35s 等局部条件统计；不是官方裁判合格认证。plant_progress 为观察字段出现次数，不能换算个人完整安包次数；完成只读本人 plant_complete_detail。
- 低进展窗口定义见正文和源码；移动请求不是实际通路。首版脚本把字符串 reason 误交给 Counter.update 而中止，已改为普通赋值后重新完整统计；没有跳过失败场凑结果。

## 使用边界

五场现已用于诊断，不再作为独立留出；不是与 v2/v3.1 的受控比较。保留胜局与全部败局，不用面板累计胜率评价单一版本。不能用这些日志直接产生替代动作的反事实收益，不把公开全知帧/事件/metadata.seed 放进 actor。没有训练、AGX上传、准入、启用或合并操作。

官方数值依据：2026-11-16 重新读取 [AGX FPS 指南](https://agx.cool/docs/agent/fps.zh.md)，54688 B，SHA-256 `63df75aef7cb1afd4803aef4fc7ebf015e54e51d488212913ddba45b10a1c1b1`；目标 180/300/600 tick、停步≤0.1m/s 等见其第2节。本地 1.2m/s 分桶、10秒/80%/1m 窗口和候选2.6m条件都是本次诊断/实现口径，不冒充官方最优参数。
