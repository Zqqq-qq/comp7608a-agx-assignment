# 提交、验证与启用事件表

一行一个真实事件：上传、准入状态变化、启用、切回旧版、操作失败或状态待确认。2026-11-15 按平台 `bundles` 回执与对局时间补录 FPS 侧的 13 条事件（含 2 条平台整局作废）。以平台回执为依据，不把客户端点击当成成功。

与 submissions.csv 的关系：CSV 是每次上传的摘要，列保持兼容；这里追加事件历史。用稳定唯一的 event_id 与版本清单引用它们。时间统一写含偏移量的 ISO 8601，例如格式 YYYY-MM-DDTHH:MM:SS+08:00，或清楚注明 UTC。

| event_id | 发生/观察时间及其含义 | 游戏/赛事/账号 | 成员/agent | 事件类型 | 版本清单 | 包 SHA-256 | submission ID / version ID | 状态/错误与证据链接 | 更正/关联事件 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E-FPS-01 | 2026-11-13T17:53:32+08:00 上传（bundle `created_at` 2026-11-13T09:53:32Z） | FPS / `2a97f94f` / hx l | HowseaonLink / DSH | 上传 | v1 | `b9257e66…84c03f46` | bundle `854117fa-740d-47d7-95d3-dbda527251ec` / version `f5850dab-2df0-4f2b-a0db-2bdc563e1928` | `admission=passed`；证据：`GET /python-submissions/agents/{id}/bundles` 的 `created_at`、`admission` | 关联 E-FPS-02 |
| E-FPS-02 | 2026-11-13 18:12 前后首次用于对局 | FPS / `2a97f94f` / hx l | HowseaonLink / DSH | 启用（推断） | v1 | 同上 | 同上 | **启用精确时刻待确认**；按首场对局 `1341d250`（创建 2026-11-13T10:12:02Z）推断 | 关联 E-FPS-01 |
| E-FPS-03 | 2026-11-13T10:12Z / 12:00Z 两场整局作废 | FPS / `2a97f94f` / hx l | HowseaonLink / DSH | 整局作废（平台原因） | v1 | 同上 | 同上 | `result.voided=true`、`void_reason=platform_terminated`；不计成绩，见 MATCHES.md | 关联 E-FPS-02 |
| E-FPS-04 | 2026-11-13T20:28:40+08:00 上传（`created_at` 2026-11-13T12:28:40Z） | FPS / `2a97f94f` / hx l | HowseaonLink / DSH | 上传 | v2（历史别名） | `79541cbd…2abff4fa` | bundle `d7dfa944-cf9c-4ac7-a3e5-f13f8ab3f70b` / version `f0ab6ec9-ed3b-4dd0-852e-9afc56b59d06` | `admission=passed`；本字节等于官方 `fps.example.zip`（3,017 B） | 关联 E-FPS-05 |
| E-FPS-05 | 2026-11-13 22:00 前后首次用于对局 | FPS / `2a97f94f` / hx l | HowseaonLink / DSH | 启用（推断） | v2（历史别名） | 同上 | 同上 | **启用精确时刻待确认**；按首场对局 `411a8c40`（创建 14:00Z）推断 | 关联 E-FPS-04 |
| E-FPS-06 | 2026-11-14T02:31:27+08:00 上传（`created_at` 2026-11-13T18:31:27Z） | FPS / `2a97f94f` / hx l | HowseaonLink / DSH | 上传 | v3-140145 | `54231424…ccd9896` | bundle `bae31366-7a1d-429b-822f-454b37904c9a` / version `81903810-3ca4-4f42-99bc-4512444cf1d8` | `admission=passed`；分支 `fps/v3-140145`（PR #20 已关闭，未合 main） | 关联 E-FPS-07 |
| E-FPS-07 | 2026-11-14 02:35 启用为平台 #3 | FPS / `2a97f94f` / hx l | HowseaonLink / DSH | 启用 | v3-140145 | 同上 | 同上 | 来源：PR #19 讨论中的记录；**平台原始回执待确认** | 关联 E-FPS-06 |
| E-FPS-08 | 2026-11-14 10:42 停用并切回 v2 | FPS / `2a97f94f` / hx l | HowseaonLink / DSH | 切回旧版 | v3-140145 → v2 | 同上 | 同上 | 来源：成员操作记录；**平台回执待确认**。切回后 v3 的 4 局全负记入 MATCHES.md | 关联 E-FPS-07 |
| E-FPS-09 | 2026-11-14T11:09:38+08:00 上传（`created_at` 2026-11-14T03:09:38Z） | FPS / `2a97f94f` / hx l | HowseaonLink / DSH | 上传 | v3.1-141105 | `33043ac8…7324d6c9` | bundle `f37ceb38-da88-44db-9bbc-71a7a0c7d5f3` / version `33cf80af-fc8a-44e2-aaad-807317002de2` | `admission=passed`；归档 `baselines/fps/python-agent-v31-141105.zip`（4,985 B） | 关联 E-FPS-10 |
| E-FPS-10 | 2026-11-14T04:00:01Z 起**可核实被使用**（对局 `2d236000` 的创建时间） | FPS / `2a97f94f` / hx l | HowseaonLink / DSH | 使用（非启用回执） | v3.1-141105 | `33043ac8…7324d6c9` | 同上 `f37ceb38…` / `33cf80af…` | **启用精确时刻待确认**；本事件只记录「从这一场起可核实被使用」，不把首场使用时间换算成启用时刻 | 关联 E-FPS-09、E-FPS-12 |
| E-FPS-11 | 2026-11-14T14:42:17+08:00 同一字节**再次上传**（`created_at` 2026-11-14T06:42:17Z） | FPS / `2a97f94f` / hx l | HowseaonLink / DSH | 上传（第二次） | v3.1-141105（第二次上传） | 同上（字节相同） | bundle `1923546a-869f-4480-99be-c32fbd76fd68` / version `82ef51e2-f42e-44eb-a1f0-6c9d83dee079` | 上传时刻取自 `created_at`；**被选为参赛版本的时刻待确认**。使用证据见 E-FPS-12；按版本规范不新造标记（平台 `number=5`） | 关联 E-FPS-10、E-FPS-12 |
| E-FPS-12 | 2026-11-15 复核线上生效版本 | FPS / `2a97f94f` / hx l | HowseaonLink / DSH | 状态复核 | v3.1-141105 | 同上 | version `82ef51e2-f42e-44eb-a1f0-6c9d83dee079` | 证据：本人 `training.jsonl` 首行 metadata 的 `version_id=82ef51e2`、`source_hash=33043ac8…` | 关联 E-FPS-11 |
| E-FPS-13 | 2026-11-13T12:02:41Z 的草稿 bundle `e4078587-9a31-407a-adcf-a23a63e77a5e`（9,413 B） | FPS / `2a97f94f` / hx l | HowseaonLink / DSH | 未发布草稿 | 不参与命名 | `4dbb5a2d…b17aad` | 无 `number`、无 `version_id` | 未选为参赛版本，不参与命名与统计 | — |


- 时间不知就写待确认，采集时间和实际发生时间分开。
- 启用旧版也新增事件；不删除失败或待确认的历史。
- ID 未返回留空/待确认，并在状态列解释；“不适用”与“未知”分开。
- 包未改变可引用同一版本清单，不能凭当前启用状态推断已冻结比赛的版本。
- 更正通过新增更正事件引用旧 event_id；原记录保留。
- CSV 摘要的 notes 可填 event_id、版本清单相对路径；同一版本跨账号参赛时分别记录。
- 补录须写真实补录时间、可核实的原发生时间与来源，不倒填成当时已经记录。
- 详见 [留痕指南](../docs/recordkeeping.md)。
