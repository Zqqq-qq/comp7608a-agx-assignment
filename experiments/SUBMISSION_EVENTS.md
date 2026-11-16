# 提交、验证与启用事件表

一行一个真实事件：上传、准入状态变化、启用、切回旧版、操作失败或状态待确认。本分支新增V3.2的使用证据补录；上传/启用精确事件仍待回执，不用比赛创建时间冒充操作时间。以平台回执为依据，不把客户端点击当成成功。

与 submissions.csv 的关系：CSV 是每次上传的摘要，列保持兼容；这里追加事件历史。用稳定唯一的 event_id 与版本清单引用它们。时间统一写含偏移量的 ISO 8601，例如格式 YYYY-MM-DDTHH:MM:SS+08:00，或清楚注明 UTC。

| event_id | 发生/观察时间及其含义 | 游戏/赛事/账号 | 成员/agent | 事件类型 | 版本清单 | 包 SHA-256 | submission ID / version ID | 状态/错误与证据链接 | 更正/关联事件 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ZQQ-V32-USE-20261116-1 | 2026-11-16T19:05:40+08:00 为补录/观察时刻；原上传/启用时刻待确认 | FPS / 2a97f94f / Zqqq-qq | 用户此前上传；Codex本次核对 | 已结束对局实际使用证据 | [使用补录](versions/v3.2-platform-feedback-20261116.md) | 743ccdc4f1b15280dae899d4e5af64b893100e321d65fcd63303ed6ad6f1ebbf | version 988114e7-bd4e-4a0d-b1a4-3a5b9f0f65df；submission/bundle待确认 | [逐场metadata/hash/结果](evidence/F004-v32-platform-20261116/summary.json)；不是新上传或新启用 | 原冻结清单状态保留为交付历史 |
| ZQQ-V32-USE-20261116-2 | 2026-11-16T19:05:40+08:00 为补录/观察时刻；原上传/启用时刻待确认 | FPS / 2a97f94f / Zqqq-qq | 用户此前上传；Codex本次核对 | 已结束对局实际使用证据 | [使用补录](versions/v3.2-platform-feedback-20261116.md) | 743ccdc4f1b15280dae899d4e5af64b893100e321d65fcd63303ed6ad6f1ebbf | version e1faa6da-5043-484a-90cd-9a793a4cd19f；submission/bundle待确认 | [逐场metadata/hash/结果](evidence/F004-v32-platform-20261116/summary.json)；不是新上传或新启用 | 原冻结清单状态保留为交付历史 |

- 时间不知就写待确认，采集时间和实际发生时间分开。
- 启用旧版也新增事件；不删除失败或待确认的历史。
- ID 未返回留空/待确认，并在状态列解释；“不适用”与“未知”分开。
- 包未改变可引用同一版本清单，不能凭当前启用状态推断已冻结比赛的版本。
- 更正通过新增更正事件引用旧 event_id；原记录保留。
- CSV 摘要的 notes 可填 event_id、版本清单相对路径；同一版本跨账号参赛时分别记录。
- 补录须写真实补录时间、可核实的原发生时间与来源，不倒填成当时已经记录。
- 详见 [留痕指南](../docs/recordkeeping.md)。
