# Zqqq-qq 最新十场 FPS 四项导出归档（2026-11-17）

补录时刻：2026-11-17T16:24:22.189909+08:00。按本次冻结的 API 两页快照，选择本人参与且已有 finished_at 的最新十个唯一 FPS match，按 finished_at 倒序；不以胜负筛选。采集过程中出现的新局不静默加入本批。无新实验编号，不运行策略/训练或切换参赛版本。

公开帧/事件/场景 **30/30 已保存且逐行 JSON/gzip 校验通过**；本人训练日志 **6/10 已保存，6/10 完整性及身份核对通过**。已保存共 36/40 份原件、1,119,638,144 字节；已取得本人决策 218,223 条。尚缺的导出不得当作完整训练批次。

## 逐场清单

| match / 创建时间（北京） | 地图 / API席位 | 本队比分 | 四项导出 | 参战版本证据 |
| --- | --- | --- | --- | --- |
| [b82aba02-462b-4678-8f67-8e6d72bee6de](https://agx.cool/#/matches/b82aba02-462b-4678-8f67-8e6d72bee6de) / 11-17 14:16 | mirage-cs2-v54 / 8 | 13:11 | 公开3份通过；本人日志待补 | 待本人日志确认，禁止用当前启用版本代填 |
| [8b350b82-5a89-4ed4-a8d6-65fa9c806f3a](https://agx.cool/#/matches/8b350b82-5a89-4ed4-a8d6-65fa9c806f3a) / 11-17 12:16 | molo-r3-v54 / 6 | 8:13 | 公开3份通过；本人日志通过 | version e1faa6da-5043-484a-90cd-9a793a4cd19f；ZIP 743ccdc4f1b1 |
| [7f17497d-03ac-48a8-9da9-56f90a71605f](https://agx.cool/#/matches/7f17497d-03ac-48a8-9da9-56f90a71605f) / 11-17 10:15 | mirage-cs2-v54 / 2 | 13:10 | 公开3份通过；本人日志通过 | version e1faa6da-5043-484a-90cd-9a793a4cd19f；ZIP 743ccdc4f1b1 |
| [2df4b71e-08bb-41a0-b899-ff4de556fb74](https://agx.cool/#/matches/2df4b71e-08bb-41a0-b899-ff4de556fb74) / 11-17 08:00 | nevaio-r3-v54 / 4 | 10:13 | 公开3份通过；本人日志待补 | 待本人日志确认，禁止用当前启用版本代填 |
| [42dffd6c-9c39-41f4-b9da-f3ef527a499e](https://agx.cool/#/matches/42dffd6c-9c39-41f4-b9da-f3ef527a499e) / 11-17 06:17 | mirage-cs2-v54 / 0 | 9:13 | 公开3份通过；本人日志通过 | version e1faa6da-5043-484a-90cd-9a793a4cd19f；ZIP 743ccdc4f1b1 |
| [d51b7205-12a1-463c-8162-95a0ec1e997c](https://agx.cool/#/matches/d51b7205-12a1-463c-8162-95a0ec1e997c) / 11-17 04:13 | mirage-cs2-v54 / 2 | 13:11 | 公开3份通过；本人日志待补 | 待本人日志确认，禁止用当前启用版本代填 |
| [a068abeb-8e00-4176-84c0-c7430021ed3e](https://agx.cool/#/matches/a068abeb-8e00-4176-84c0-c7430021ed3e) / 11-17 02:19 | nevaio-r3-v54 / 2 | 6:13 | 公开3份通过；本人日志通过 | version e1faa6da-5043-484a-90cd-9a793a4cd19f；ZIP 743ccdc4f1b1 |
| [15132d09-dd91-43d2-ad37-9879833fca6c](https://agx.cool/#/matches/15132d09-dd91-43d2-ad37-9879833fca6c) / 11-17 00:15 | dust2-cs2-v54 / 1 | 13:5 | 公开3份通过；本人日志通过 | version e1faa6da-5043-484a-90cd-9a793a4cd19f；ZIP 743ccdc4f1b1 |
| [e13d9e38-e77a-44c1-9eb2-f40b2645d172](https://agx.cool/#/matches/e13d9e38-e77a-44c1-9eb2-f40b2645d172) / 11-16 22:14 | molo-r3-v54 / 9 | 13:3 | 公开3份通过；本人日志通过 | version e1faa6da-5043-484a-90cd-9a793a4cd19f；ZIP 743ccdc4f1b1 |
| [9f96abff-94c7-4032-975b-c5599341415f](https://agx.cool/#/matches/9f96abff-94c7-4032-975b-c5599341415f) / 11-16 20:00 | nevaio-r3-v54 / 7 | 12:12 | 公开3份通过；本人日志待补 | 待本人日志确认，禁止用当前启用版本代填 |

## 原件、代码与版本

- 原件受限根目录：`/Users/sschy/Documents/Codex/AGX-data-archive/Zqqq-qq/2026-11-17-latest10`（目录 0700），每场独立子目录，保留两页 API 快照、selected.json、下载回执、公开完整性检查、本人日志校验和版本原件。该路径是本机保管位置，**不是组员可直接下载的云端链接；本批尚无异地备份**。按约定由 Zqqq-qq 转交同 hash 原件，公开三份也可从各局页面重新下载。
- [机器可读清单](evidence/ZQQ-FPS-BATCH-20261117/manifest.json)保存每份原件完整 SHA-256、大小、行数、相对路径，以及实际 version UUID/source_hash。仅将小型清单与说明提交 Git，完整日志不进源码仓库。
- 逐场归属只取本人 metadata.participants，核对 job_id/seat/team 与 API 及 outcome 比分。日志完整性校验使用 PR #25 commit `d486629a34ae4c200f264fbdb5b31c15e6cd1e70` 的 training.py，解析器 hash 见清单。footer 的 hash 只覆盖原始决策字节，文件整体另有 SHA-256；这不是 metadata 的密码学认证。
- 已取得日志中若 source_hash 为 `743ccdc4f1b15280dae899d4e5af64b893100e321d65fcd63303ed6ad6f1ebbf`，对应 [PR #34 的 V3.2 冻结包、源码和完整参数](https://github.com/Zqqq-qq/comp7608a-agx-assignment/tree/013d225e1efa55109bd26a146d1d63f524411b67/fps/candidates/v3.2)，实际源码 commit `67909c19b0e9c73e07da08f5310d8c97631f458d`。同包版本不因平台显示序号变化视为新策略。
- 本机 `versions/V3.2/` 同时保留原 ZIP、agent.py、changes.py、冻结清单；源码 SHA-256 `5c094e8aeeff1a0d94fad448b9296b82d6fe4646de821cb7a0eaadd407d250ad`。未取得的版本写未知，不推断。

## 导出失败与重试

- AGX 登录页面：各局→对局详情→下载我的日志。本次多场曾返回“训练数据暂不可用，请稍后重试；若持续失败，请联系管理员。”，部分重试后成功；失败不等于该场没有参赛或没有动作。每场最终状态以本清单与文件校验为准。
- 只接受实际落盘、metadata.job_id 与本人席位相符且 footer 完整的 training 文件；一次文件下载事件曾得到 public-events 文件，已排除，不冒充训练日志。网页“已下载”也必须核对实际路径与文件。
- 缺项应保留到后续补录，不以其他局、同伴席位或合成日志填充；补齐后追加说明和新采集时间，旧回执保留。

## 后续用途与边界

- 本批是采集/完整性留痕，尚未作策略性能或仿真校准。仅来源核验不把样本自动视为训练集；后续若用于诊断/拟合，须将整场标为已使用，另留未用整场验证。公开全知帧/事件不能作为 actor 的隐藏输入。
- kills 用本人 kill_reward.killer，deaths 用 kill.target，HP 伤害和 fire/hit 来自公开事件；不把 attackers 中的助攻当纯击杀，也不把 hit/fire 事件比称逐发命中率。清单 stats 仅做归档核对，不证明策略提升。
- 多账号同场不重复计独立样本；本批不包含同伴的私人日志。30/40 与40/40分开写，本地/上传/启用/排名分开写。与 #27/#30/#34 并行合并时按完整 match ID+账号去重，保留双方记录。

本次最终缺口：`b82aba02`、`2df4b71e`、`d51b7205` 的本人日志返回暂不可用；`9f96abff` 返回请求超时。各场已尝试并重试，原件仍缺；[UI 状态补录](evidence/ZQQ-FPS-BATCH-20261117/export-receipts.json) 不冒充失败发生时的逐次精确时间。后续只补上述训练导出，并按同一 match/席位校验，不需要覆盖已归档公开三份。
