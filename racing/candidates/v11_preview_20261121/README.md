# V11 跨赛道预览控制器（平台实战基线）

状态：**候选源码已归档；两场平台正式对局有真实 training export 验证。** 不是已训练的强化学习模型；未运行本地 GPU 四圈比赛。

## 文件与原样 ZIP

- `agent.py`：独立 Python 标准库策略，使用可见的 self/preview/weather/rivals，曲率前瞻、横向/航向反馈和保守速度规划；不加载 Parkland 专属路线。
- `design.json`：实际上平台提交的完整赛车设计。
- `platform_v11_preview_pilot_20261121.zip`：**原样保留**的平台上传包（根目录仅 `agent.py` + `design.json`，不含目录项或 NPZ）。
- `test_platform_trace.py`：非参赛包内容；对真实训练导出回放调用 `act()` 检查动作合法性，**不能代替物理闭环比赛**。

ZIP SHA-256: `381c4ae9a1086657adaebb380f85e1b35fda60253fce76e450ce96841c913bed`（3278 字节）。
源码 SHA-256: `b457fbab89685b8944446aedd837aacc689e360c4fa9f83e1ac200e753c591e8`。
设计 SHA-256: `e18e31487c5322c206dab4ef431556bde0bfc5ccb8d3514a83972ccfcb6faf0e`。
本组口头版本名 `V11` 与平台自增版本序号不同；平台日志仅可核对 UUID 和源码哈希。

## 已验证的 AGX 正式比赛

赛事 `rsi-racing-4.4`；两场 `metadata.participants[0]` 均确认：
`version_id=7ddc947a-f628-4219-b76c-32cc575f6bfa`、`source_hash=381c4ae9...`。这两条证据来自用户提供的 `training.jsonl`，尚未取得平台 match ID / 完整结果页 URL；比赛条件/随机种子不同，不构成严格 A/B。

| 赛道 | 原始训练导出文件 / export job ID | seed | 正式名次 / 积分 | 圈数 / 终态 | 最快圈 | 排位赛 |
| --- | --- | --- | --- | --- | --- | --- |
| Highland | `training-13d1bd06-197e-4850-bef0-a89f52be11fd.jsonl` / `13d1bd06-197e-4850-bef0-a89f52be11fd` | 1828641718 | **1/10，25** | 3 圈，`running`（`absolute_time_limit`） | 223.698 s | 第 2 |
| Parkland | `training-c0daf285-cfa8-43b3-be57-ea175eefdda3.jsonl` / `c0daf285-cfa8-43b3-be57-ea175eefdda3` | 1140018477 | **5/10，10** | 3 圈，`finished`，落后第一名 1 圈（`all_terminal`） | 177.405 s | 第 6 |

Parkland 冠军最快圈 104.191 s，约比 V11 快 70%（以冠军圈速为基准）；V11 以稳定性为先，**仍明显缺少圈速**。Highland 同场另一车最快圈 174.768 s，V11 的第一名不代表单圈最快。两场平台回调 `fault=0`。

较大的原始 `training.jsonl`（约 97MB 和 65MB）**未进入 Git 仓库**；它们由 Yuxiao 作为平台导出保存，成员需要原始证据时另行共享。完整版本说明见 `experiments/versions/RACING_V11_PREVIEW_20261121.md`。

## 审核 / 后续

- 可复制本目录 `agent.py` 与 `design.json` 调整出新的候选，但**不要覆盖这个已赛验 ZIP**。
- 下一版 `V11.1` 建议以安全边界为约束，优化湿地转弯速度与制动；先积累不同赛道/天气平台结果，再用相同条件尽可能对照。
- 本次仅是 GitHub 归档 / PR，不代表新平台上传、准入或启用，亦未训练 RL。
