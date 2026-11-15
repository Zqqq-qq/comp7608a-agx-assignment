# Zqqq-qq FPS：2026-11-15 已结束对局归档

按用户要求执行，范围仅本人 FPS；不是 HowseaonLink 的 #27 数据，也不覆盖同伴记录。
取数截止快照：`2026-11-15T11:23:47.221016+00:00`；列表 total=20、returned=20，20 个唯一 match 全部已结束；不包含未来结束的对局。

完成 **20 场 × 四份原件 = 80 份数据**：公开帧/事件/场景各20份，本人训练日志20份。共 **678,491 条决策**，数据原件 **2,850,884,525 B（2.851 GB）**。

- 19 场非作废：其中测试期10场、正式评级期9场；1场平台作废单列诊断，不混入胜负/定级统计。
- B001：最早10场非作废；B002：后9场，截止快照尚未满10场也保留归档；作废1场在 diagnostic-voided。批次是整理单位，不占 F 编号。
- 60份公开原件完成 gzip/JSONL 解码与非空检查；20份本人日志通过严格结构、席位、match ID、footer rows/raw_bytes/SHA-256/seat_calls 检查；所有日志 fault 决策数均为0。这不证明官方物理一致、日志元数据经签名认证或作废局有效。
- 本人日志首行 metadata 的 complete=false 是流式开始标记，最终完整性以末行 export_complete.complete=true 与实际逐行校验为准。

## 文件与代码入口

- [逐场清单 matches.csv](matches.csv)：时间、地图、席位、批次、测试期/作废、实际version UUID、ZIP hash、决策数与公开事件指标。
- [完整归档清单 manifest.json](manifest.json)：每份原件路径/字节/SHA-256/采集时间/完整性、平台身份、来源、访问条件和失败恢复；不含原始轨迹。
- 本机原件：`/Users/sschy/Documents/Codex/AGX-data-archive/Zqqq-qq/2026-11-15`。这是仓库外目录，权限0700；**本机路径不是同伴可直接访问的云盘链接**。Zqqq-qq可按需通过约定的受限方式提供对应 match 目录；本次未上传云盘、未建立异地备份。
- 归档有3个从本人版本历史实际下载的ZIP，对应2种字节身份；小文件源码只在本机 versions/<sha>/source/ 解出保存，ZIP原件不改。Git 中对应官方归档仍为 baselines/fps/python-agent.zip / python-agent-v2.zip，未新增重复官方包。

## 版本身份的重要发现

最新已结束对局 `9543b27d-5dd5-4543-8548-faa858f7c6bf` 的本人metadata给出 version UUID `0dbffec5-46c6-42a3-a292-713cc32ecc58`、ZIP SHA-256 `79541cbda794b2c135486cbe6a21d0d21911ea133ff218f9993bf9702abff4fa`。

本人版本历史显示的 v2、v3 下载ZIP都是3017 B、SHA-256 `79541cbda794b2c135486cbe6a21d0d21911ea133ff218f9993bf9702abff4fa`，与仓库官方FPS v2包逐字节身份相同；v1为510 B、SHA-256 `b9257e663eb16b307c4c6d258a17d5f5d9e64ea25d2e2c711354b30384c03f46`。**平台序号、bundle UUID、version UUID 与代码字节身份分别记录，不以“上传了v3”推断代码已改进。**

20场实际version UUID均由各场本人日志直接读取；同一ZIP匹配多个bundle时，不仅凭hash/当前启用状态硬填该场bundle UUID。本人原开发源码commit与精确启用回执未取得，不用仓库官方归档commit冒充本人开发commit。此发现不替代班级计分账号登记核对。

## 数据用途、划分和局限

仅做采集、完整性与公开事件统计，没有将这一批用于训练或新仿真校准，也未声明新策略提升。公开全知帧/事件只能用于离线复盘/合规标签与仿真校准，不能扩大actor合法observation；已用过的e85b7249训练日志在历史FPS Lab校准中使用，明确不能重新当独立留出。本次全部标未分配，不把相邻帧随机拆为训练/验证；后续按整场、版本与既往使用情况再分 calibration/validation/heldout。

公开事件的 fire 是实际射击事件数，hit 是命中事件，damage 为 hit.hp_damage 加总；plant_starts/defuse_starts 仅起手，不是完成数。不以队伍胜负或个人开火/伤害单独证明策略因果收益；队友/对手/地图/运行profile未受控。本地胜率不能替代AGX实测。

## 已保留的失败与后续

公开帧首轮有一次SSL EOF，重试成功并在本机下载状态保存旧失败；本人导出等待曾超时，最终20份均取得并通过校验。e85b7249复用此前用户提供且已在Downloads的原件，保存原mtime及hash，不冒称本次新下载；其他场次由本人登录页按钮导出。

待成员复核本清单；原件受限转交/异地备份尚未执行。没有自动持续监控，新增比赛须下次另行清点；没有改策略、上传、启用、训练或合并PR。

规范依据：主分支 docs/recordkeeping.md / AGENTS.md §7A；[PR #25 十场归档要求](https://github.com/Zqqq-qq/comp7608a-agx-assignment/blob/fps/fpslab-environment/docs/fpslab/ten-match-cycle.md) 与 [批次模板](https://github.com/Zqqq-qq/comp7608a-agx-assignment/blob/fps/fpslab-environment/docs/fpslab/BATCH_TEMPLATE.md)。本次执行用户已明确要求的流程，不替其他成员确认尚未合并的全局政策。
