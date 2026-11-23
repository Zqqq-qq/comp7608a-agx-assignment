# FPS_EXTERNAL_V22_20261123：外部完整 V22 包

## 身份、来源与完整配置

- 记录日期：2026-11-23（北京时间）；Zqqq-qq 提供文件与截图，Codex 协助原样归档、解读及检查，其他成员复核待完成。
- 来源：用户提供 `submission_v22.zip`，源码头署名 o55man；原下载 URL、原作者许可/发布许可证、原始开发仓库 commit 未提供。不是 AGX 官方 starter，不继承本组 V3.x 名称。
- 本库原件冻结 commit：`749955607d45bdf1ec56e8bfd08799b601951bee`。冻结原件之外只增加文档、证据与检查脚本，不修改 ZIP 或其中源码。
- 基于 main：`7333e0ae78094741e79646a9297cc75283866b18`；分支 `fps/v22-reference-20261123`；本次 PR 由该分支查看。原件 commit 是精确来源，不以文档后续 commit 替代。
- [完整目录、所有 10 文件 hash/大小与来源](../../fps/candidates/external-v22-20261123/manifest.json)；全部默认开关/地图范围在 [features.py](../../fps/candidates/external-v22-20261123/features.py)。静态表与源码原样保留，不仅摘要参数。
- 本包无 NPZ/模型训练器。静态表注释声称公开录像生成，但生成器、数据清单、种子/划分、版本及训练授权未提供，未复现生成链。
- 实验编号：不适用，本次是外部参考归档与检查，未发起策略对照实验，不预占 F 编号。

## 可取回的实际包

- [submission_v22.zip](../../fps/candidates/external-v22-20261123/submission_v22.zip)，126,467 B。
- SHA-256：`04d198a22a8fb1d9ca946958d0af5f9546817b28a670e68b98fff8febc03d94f`。
- 解包源码合计 317,457 B；单文件最大 113,043 B；10 个根目录 `.py`，解出源码与 ZIP 条目逐字节匹配，未重新打包。
- 本目录 README/check_package.py/check-results.json、截图、版本清单都不是比赛包内容。

## 实际验证

- `python3 fps/candidates/external-v22-20261123/check_package.py --training <本人已提供的 training-e85b7249-0252-45be-a90f-05fc6e67d5fb.jsonl> --limit 2000 --output fps/candidates/external-v22-20261123/check-results.json`
- [结果原件](../../fps/candidates/external-v22-20261123/check-results.json)：Python 3.13.16；ZIP CRC、条目/hash、源码编译、独立解包导入通过；Borgo/Nevaio 图各 1,777/1,965 个节点成功解码。
- 已有本人 Mirage 日志前 2,000 条 observation（buy 120、live 1,880）开环重放：绕过外层吞异常直接调用内部 `Player.act`，无直接异常、无 observe 异常；1,881 条非空动作。用于检查接口兼容，**不是模拟比赛/评分，也不构成正式协议验证**。原日志 SHA-256 `fb1342b46c7808883763afa42c552177022e14f61f1637e504d1f57a25082ac5`，仅保存摘要，不重复入库原始私人日志。
- 本机 CPU 时间在结果文件中，只反映此次样本，未模拟平台容器预算、并行席位、最大时长或其他地图。没有本地闭环胜率、CUDA/RL 训练或 AGX 对照结果。
- AGX 文档读取：2026-11-23，`https://agx.cool/docs/agent/fps.zh.md`；只用于解释合法 observation/action 与数据导出，不能由此认定多账号协作获准。

## 平台关联与证据缺口

用户于本聊天报告：已在新账号上传并使用本代码。该状态为用户陈述，尚未独立核对；账号别名、submission/version UUID、准入/启用回执、精确时间和首场实际版本/四份数据待补。

本次未替用户创建账号、上传、切换或新开比赛。因此不伪造 submissions.csv、SUBMISSION_EVENTS.md、MATCHES.md 的已完成行。收到证据后按 [留痕指南](../../docs/recordkeeping.md) 追加，并将原策略线与新研究线分开；已登记 grading account 不自行改变。

截图中的对手身份、排名、协议准确率及性能数字全部是待核实线索；三张截图来源/哈希在 [证据清单](../evidence/FPS_EXTERNAL_V22_20261123/sources.json)。当前只确认源包内容，不确认第三方作者或领先成绩。
