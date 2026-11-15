# 提交、验证与启用事件表

一行一个真实事件：上传、准入状态变化、启用、切回旧版、操作失败或状态待确认。**模板当前没有实际事件**。以平台回执为依据，不把客户端点击当成成功。

与 submissions.csv 的关系：CSV 是每次上传的摘要，列保持兼容；这里追加事件历史。用稳定唯一的 event_id 与版本清单引用它们。时间统一写含偏移量的 ISO 8601，例如格式 YYYY-MM-DDTHH:MM:SS+08:00，或清楚注明 UTC。

| event_id | 发生/观察时间及其含义 | 游戏/赛事/账号 | 成员/agent | 事件类型 | 版本清单 | 包 SHA-256 | submission ID / version ID | 状态/错误与证据链接 | 更正/关联事件 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |

- 时间不知就写待确认，采集时间和实际发生时间分开。
- 启用旧版也新增事件；不删除失败或待确认的历史。
- ID 未返回留空/待确认，并在状态列解释；“不适用”与“未知”分开。
- 包未改变可引用同一版本清单，不能凭当前启用状态推断已冻结比赛的版本。
- 更正通过新增更正事件引用旧 event_id；原记录保留。
- CSV 摘要的 notes 可填 event_id、版本清单相对路径；同一版本跨账号参赛时分别记录。
- 补录须写真实补录时间、可核实的原发生时间与来源，不倒填成当时已经记录。
- 详见 [留痕指南](../docs/recordkeeping.md)。

| r004-v4-result-20261115-01 | 2026-11-15T12:00:09Z 开始；qualifying 192.87 s 处 | racing / bcc44669-5482-4b79-afec-6c5a1be3cf30 / QiuQiu-xuan | QiuQiu-xuan / DSH | 正式对局结果：qualifying retired/damage | [R003](R003-candidate-v2.md) | `6aa147ef4bce9d9b171c062e3c8cd99f2bf15f34f21ccac4b7970e4f9a790826` | submission `e95ce555-f02f-4cb7-8f05-a0061a006437` / version v4 `e8b67ae0-0bfb-412d-af18-409d1c3b74c8` | crossover s=5421.3、n=4.53、v=0、damage；unclassified；position 5；v4 边距不足 | 由 [R004](R004-crossover-v5.md) 的 v5 取代 |
| r004-v5-20261115-01 | 2026-11-15T12:30:45Z（上传；北京时间 20:30:45） | racing / rsi-racing-4.4 / QiuQiu-xuan | QiuQiu-xuan / DSH | 上传 + 准入通过 | [R004](R004-crossover-v5.md) | `55c6f7367c6c9a09ca17ff653315fc2be7cbcb4572a1dee62f714a3bb9dbc0dc` | submission `2cb2e66a-b39e-430f-a185-46e1e7c62035` / version v5 `16500f0e-56a0-4670-adc9-c9c511e9b2e6` | 准入 passed；平台页面称新对局使用最新上传；首场待确认 | — |

| r004-v5-result-20261115-01 | 2026-11-15T14:00:08Z 开始；finish 1560.07 s 处 | racing / abb67d05-5cdf-4fb2-8403-39fe9791c7c6 / QiuQiu-xuan | QiuQiu-xuan / DSH | 正式对局结果：finished | [R004](R004-crossover-v5.md) | `55c6f7367c6c9a09ca17ff653315fc2be7cbcb4572a1dee62f714a3bb9dbc0dc` | version v5 `16500f0e-56a0-4670-adc9-c9c511e9b2e6` | parkland 湿地；P6；503.549 s；无进站；无 DNF；quali 129.807 s P7 | — |
