# v3.3.1：对照同伴 v3.1 诊断，修正本人的 v3.3

**供 Zqqq-qq 手动上传的待实测候选。** 未上传、准入、启用或产生新成绩；不是训练得到的模型。由本人的 [v3.3](../v3.3/README.md) 继续修改，原 v3.3 冻结源码和 ZIP 保留，官方 v2、同伴 v3.1 均未覆盖。讨论和审阅统一在 [PR #34](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/34)。

## 先看哪些资料、用了谁的数据？

- 同伴代码：`fps/agent/agent.py`，main commit `16ca31b116569627bc0ca25e1ecab24e2b934035`；对应 `baselines/fps/python-agent-v31-141105.zip`。
- HowseaonLink 的 [PR #33 诊断](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/33)，本次读取 head `66b34c719c11ec223f016729b007c726260261aa` 的 `docs/fps-v31-diagnosis-and-ai-plan.md`。来源/hash见[清单](../../../experiments/evidence/V33-peer-check/peer-sources.json)。
- 复用的是同伴公开的代码问题诊断，不把其14场统计冒称本人的实验，也未读取其私有日志。文中多数场次的版本身份属于作者推断，需继续补直接证据；146个hit事件/155个fire事件不是经核验的无条件命中率，不能据此排除瞄准问题，更不能证明 RL 必然消除胜负波动。
- 回放仍只用本人已归档的19场非作废 v2、650137条合法 observation；与原 v3.3 相同，全部已用于诊断，不是独立留出。公开全知帧、metadata.seed和同伴私有数据均不进入策略输入。

## 逐项核对：哪些原来已避开，哪些这次才修？

| 同伴发现的问题 | 本人 v3.3 核对 | v3.3.1 的处理与边界 |
|---|---|---|
| 25m 门槛挡住远处可见敌人 | 没有该门槛 | 保留公开目录步枪/手枪208.0768/104.0384m包络；不代表如此远必然值得射击，仍受合法可见、瞄准和武器状态限制 |
| 接敌便一直站着 | **仍存在，不能说已避开** | 连续接敌按12tick停止输入瞄准、24tick横移循环；相邻循环反向。近距、装填/切枪、受伤立即横移，结束已有安拆包进度仍最优先 |
| 没看 shot_ready，fire 请求多于实际射击 | 已区分自动/半自动 | 保留半自动真实 trigger_state 和三物理拍窗口；自动武器保持请求由引擎时钟执行，不机械按当前拍冷却禁火。请求多不等于浪费弹药/实际开火，不能直接拿请求数优化 |
| 看不见就完全忘记 | 已有60tick合法可见位置记忆 | 保留短期回望，过期/换回合清除；不据此盲射或把旧位置当实时敌位。这里只记最近一个位置，不是完整多目标追踪器 |
| sounds 完全没用 | **仍未使用** | 新增近距左/右脚步及落地声的短暂扫视；不猜敌我、不定位、不凭声音开火。自声、远声、unknown、双侧冲突均不作为偏向依据 |

## 新机制如何工作？

1. **交火移动有明确时间上限**：60Hz物理下，12tick约0.2s、24tick约0.4s；横移输入0.65。目标持续可见时不会永远返回零移动。连续60tick以上没有接触后，下次接敌重开瞄准窗口；换回合全部清空。短暂停止输入不代表已物理停稳，不伪造反向刹车或精确掩体。
2. **受伤/忙碌处理**：仅比较本人HP下降，启动24tick移动响应；换弹、切枪期间继续横移，仍按武器时钟禁止无效射击。没有伤害来源定位，也不会覆盖本人的安拆包执行进度。受伤移动目前只在可见目标交火分支生效，无可见目标时继续原导航，不声称完整逃生策略。
3. **移动不加固定禁火门槛**：横移时若已合法瞄准、武器可用，仍可请求还击。移动散布可能降低效果，交由真实引擎判定并用新对局验证。初稿曾固定禁掉远距横移阶段的fire，已撤回，见下节。
4. **声音只提示看一下**：只有near且单一left/right的footstep、land_hard、land_soft触发。以听到时本人yaw加/减0.45rad冻结一个粗略朝向，持续18tick，60tick内不重复延长；保持原移动向量。最近合法可见位置优先于声音。声音可能属于队友，不能可靠分清前后，转向约定与收益还要用AGX真实观察/动作核对。

完整默认值见 [changes.py](changes.py) 的 CONFIG/PARAMS 与[冻结清单](../../../experiments/versions/v3.3.1.json)。`combat_mobility=False` 可关闭本次交火移动，`perception=False` 关闭记忆/扫视/声音；声音尚未独立成开关，不能用该消融单独归因声音收益。其他导航、经济、安拆包模块沿用 v3.3。

## 实际检查、失败和如何复现

- 39项合成场景检查（原29项＋10项本次回归）：接敌移动/反向、近距、忙碌、受伤与换回合、消融、重新接敌、声音限时及歧义/自声过滤、记忆优先级、安拆包优先级。
- [最终固定输入回放](../../../experiments/evidence/V33-peer-check/replay.json)：v2、v3.3.1和六个模块关闭版本逐条执行19场历史观察。JSON中的`v33`是沿用脚本的策略家族键，具体身份以`candidate_directory`和源码hash为准。
- [最终五图quick摘要](../../../experiments/evidence/V33-peer-check/local-smoke.json)、[独立单文件包加载](../../../experiments/evidence/V33-peer-check/isolated-package-load.json)与[F004追加记录](../../../experiments/F004-v33-offline.md)给出实际结果。历史回放不是反事实引擎比赛，本地quick不是官方引擎对拍。
- 初稿“远距横移时强制禁fire”在相同旧观察上仅1722次fire请求，低于原v3.3的3932次。不能凭数量判强弱，但这种固定禁火与保留合法还击的设计冲突，故撤回。保留[初稿回放](../../../experiments/evidence/V33-peer-check/replay-rejected-strafe-fire-gate.json)、[初稿本地兼容](../../../experiments/evidence/V33-peer-check/local-smoke-rejected-strafe-fire-gate.json)及[精确修改补丁](../../../experiments/evidence/V33-peer-check/rejected-to-final.patch)，它们的源码hash与最终包不同。

在仓库根目录运行：

```sh
python3 fps/candidates/v3.3.1/build.py
python3 -m unittest discover -s tests/v331 -v
python3 tests/v33/replay_archive.py <本人归档目录> <新输出JSON> fps/candidates/v3.3.1
python3 tests/v33/smoke_lab.py <FPSLab根目录> <仓库外新输出目录> fps/candidates/v3.3.1
```

build先核对官方v2包hash，再生成仅含单文件运行所需内容的agent.py；不要修改旧冻结ZIP，任何变化都应生成新标签/清单。回放脚本会输出逐场ID、原日志hash、变体动作合同和函数CPU；原始私人日志不提交Git。

## 线上验证和仍未解决的风险

使用本目录的 `AGX-FPS-v3.3.1-152351.zip`（7621 B，仅根`agent.py`），与[清单](../../../experiments/versions/v3.3.1.md)核对。上传、准入、启用和正式结算分别留证；平台显示的版本序号不一定叫v3.3.1，必须记录实际ID/hash。先查fault/超时及版本身份，再观察横移是否真的产生位移、是否顶墙、实际开火/命中/伤害、存活、推进及安拆包。

横移方向还未查询精确侧方通行/掩体，可能撞墙、暴露或降低精度；声音扫视可能被队友吸引；固定时间参数未训练、未证明最优。地图分层/梯子、精确几何、完整烟闪、团队协同、经济策略仍有限。**本次排除若干代码结构问题，不保证排除所有败因，也不保证比v2/v3.1胜率高。** 不基于该近似模拟器胜率宣布改进成功。

后续新比赛整场保留为未见评估样本，按地图、攻守、版本和对手条件解释，不能随机拆相邻帧或把公开匹配时间前后比较称严格随机A/B。每十场按小组规范归档当时参赛ZIP与四份导出、版本启用/结果索引；单项收益须另做独立版本比较。可按实测回退旧v2/旧v3.3，不能因名称更新就替代证据。
