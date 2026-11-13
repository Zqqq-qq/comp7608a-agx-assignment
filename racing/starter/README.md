# 平台官方 starter（基线）

本目录是 **AGX 平台提供的赛车 starter 原样副本**，作为所有改动的对照基线。**不要在本目录里改代码**——要改策略请另建候选目录（如 `racing/candidate/`），否则基线和候选混在一起，实验无法归因。

## 来源

- 出处：AGX「多人赛车」赛事页 →「报名并上传代码」页内预置的提交包
- 时间：2026-11-13 通过浏览器原样导出（该页没有 ZIP 下载入口，只有编辑器与附件列表）
- 平台标识：`game_id = racing`，`rules_version = rsi-racing-4.4`

## 文件

| 文件 | 大小 | 说明 |
| --- | --- | --- |
| `agent.py` | 91,113 B / 1593 行 | 平台默认车手，NumPy 实现，从 `weights_dir` 读取两份 NPZ |
| `design.json` | 677 B | 平台默认车辆设计，26 个字段，`fuel_load_kg = 12` |
| `plan.npz` | 1,492,544 B | **未入库**：平台预置附件，页面无下载入口 |
| `mechanics.npz` | 1,541 B | **未入库**，同上 |

两份 NPZ 在平台提交包里已自带；本地若要运行需要另行获取，未验证前不要假设本地可复现。

## 校验

- `agent.py`：`python -m py_compile` 通过
- `design.json`：合法 JSON，外层为 `{"design": {...}}`

## 与讲义版的区别

讲义 2026-11-12 第 14–16 页印的是**另一套简化车手**：129 行、纯标准库 `math`、无 NPZ，动作字段 7 个（缺 `override`、`aid`），车辆设计燃油 60 kg。

两者不是同一合同：

- 平台版使用 51 个 `self` 字段、9 个动作字段，接入超车资格（`override_available`）与电能辅助（`aid_available` / `aid_zone`）
- 讲义版假设固定横向加速度 10 m/s²、制动 7 m/s²，不接平台资格系统

**以平台版为准**；讲义版仅作教学对照，相关讨论见 PR #2。

## 参考

- 赛事页：<https://agx.cool/#/competitions/1eb91364-950b-5725-aa4b-3501b16860ec>
- 入门文档：<https://agx.cool/docs/racing-starter.zh.md>
- 体育规则（完整合同）：<https://agx.cool/docs/racing-sporting.zh.md>