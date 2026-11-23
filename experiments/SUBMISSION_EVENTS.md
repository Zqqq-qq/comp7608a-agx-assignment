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

| FPS-20261123-zone-upload | 2026-11-23T02:08:42.335795Z（服务器上传时间） | FPS / 2a97f94f-816a-52b7-b4b8-5925db160245 / 本人 | HowseaonLink / Codex | 上传 | fps/candidates/nevaio-zone-cover-20261123/manifest.json | 3fe7ab9e505d6c05fd70b9905bea513dcf1f15b854e51d1168f9e1dd8e9805ae | 3b656b95-3b39-49cd-9444-d981736bcfb6 / 待生成 | queued，见候选目录 upload-receipt.json | — |

| FPS-20261123-zone-admitted | 2026-11-23T02:19:43.976Z（观察时刻，准入精确时刻待确认） | FPS / 本人 | HowseaonLink / Codex | 准入 | fps/candidates/nevaio-zone-cover-20261123/manifest.json | 3fe7ab9e505d6c05fd70b9905bea513dcf1f15b854e51d1168f9e1dd8e9805ae | 3b656b95-3b39-49cd-9444-d981736bcfb6 / 036e9758-b145-4aac-8ff4-6a6cb52643a5 | passed / number 10，见 admission-receipt.json | FPS-20261123-zone-upload |

| FPS-20261123-zone-active | 2026-11-23T02:19:43.976Z（启用请求后观察时间） | FPS / 本人 | HowseaonLink / Codex | 启用 | fps/candidates/nevaio-zone-cover-20261123/manifest.json | 3fe7ab9e505d6c05fd70b9905bea513dcf1f15b854e51d1168f9e1dd8e9805ae | 3b656b95-3b39-49cd-9444-d981736bcfb6 / 036e9758-b145-4aac-8ff4-6a6cb52643a5 | HTTP 200，见 activation-receipt.json，线上效果待对局 | FPS-20261123-zone-admitted |
