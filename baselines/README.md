# Baseline 包

本目录原样存放从 AGX 下载的官方 starter ZIP，用于对照与复现；**不是参赛包，也不代表已运行、已上传或已有成绩**。

| 游戏 | 文件 | 大小 | SHA-256 | 说明 |
| --- | --- | ---: | --- | --- |
| 赛车 | [racing/python-agent.zip](racing/python-agent.zip) | 1,584,688 B | `1029B9B56FDE85E26FF4B0305A575C988D7897EAE30936434985CAF9C91A7C26` | 当前网页高级 starter（`agent.py` + `design.json` + `plan.npz` + `mechanics.npz`） |
| FPS | [fps/python-agent.zip](fps/python-agent.zip) | 510 B | `B9257E663EB16B307C4C6D258A17D5F5D9E64EA25D2E2C711354B30384C03F46` | 最小协议模板（`agent.py`，`act` 返回 `{}`） |

## 赛车官方工具与赛道数据

- [AGX Racing Kit](https://agx.cool/docs/schema/kits/agx-racing-kit.zip)：本地标定/优化/打包工具 + 三条赛道 `mapdata` + 最小策略（`agent/agent.py` 4,584 B）；不是平台提交 starter，也不含比赛引擎。
  - 2026-11-13 快照：4,463,804 B，SHA-256 `8ACFEC6452AE2B4EBBB348498AB1F25B2C1FFBE58A6FF8F1F330C82C24D73AA1`（历史值，保留）。
  - **2026-11-15 复核：已更新** —— 4,763,795 B，SHA-256 `653c41811cd11970f73fc21b23c131e68095023c820d9869a8eb24d573332afa`；本次包内清单与**增量待核实**见 [平台资料复核](../docs/platform-resync-20261115.md)（旧包字节我未保存；赛车侧影响由赛车组核对）。
- [三条赛道地图数据](https://agx.cool/docs/schema/maps/racing.html)：Parkland / Highland / Crossover，NPZ / JSON / SVG / PNG。

以上为外部链接，未随仓库归档；使用前读 kit 的 `README.md` / `SKILL.md`，并以平台准入为准。

## 为什么放在这里

仓库 `AGENTS.md` 第 8 节规定 `racing/`、`fps/` 不放平台示例原件；baseline 包需要原样保存，所以单独放 `baselines/`，由 [赛车 baseline](../racing/BASELINE.md) 与 [FPS baseline](../fps/BASELINE.md) 引用。

## 状态

2026-11-13 导入；未上传 AGX、未运行、无 admission/version/rank。下载人：QiuQiu-xuan。

## 使用边界

- 解压后按官方 SDK 教程验证；不要把 `baselines/` 整个目录压进参赛包。
- 赛车包依赖 `plan.npz`、`mechanics.npz`；FPS 包只有 `agent.py`。
- 两个包都不是训练结果或调参结果；任何成绩必须来自实际运行/平台结算。
