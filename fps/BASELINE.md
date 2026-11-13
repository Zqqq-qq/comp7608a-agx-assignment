# FPS Baseline 包

状态：2026-11-13 导入；**未上传 AGX、未运行、无 admission/version/rank**。

## 来源

- 仓库文件：[`baselines/fps/python-agent.zip`](../baselines/fps/python-agent.zip)（下载原名 `python-agent (1).zip`）。
- 由 QiuQiu-xuan 于 2026-11-13 从 AGX FPS 比赛页下载，原样存档。
- 大小：510 B；SHA-256：`B9257E663EB16B307C4C6D258A17D5F5D9E64EA25D2E2C711354B30384C03F46`。

## 内容

| 文件 | 大小 | 说明 |
| --- | ---: | --- |
| `agent.py` | 396 B | 最小协议模板：`init` 检查 `rsi-fps-5.5`；`act(observation)` 返回 `{}` |

## 说明

- 这是**协议 baseline**，不是可竞争策略；`act` 返回空动作，角色不会移动、开火或安包。
- 用途是验证 ZIP 结构、准入与计分链路；不能用于排名。
- 真正的 FPS baseline 需要导航、目标、交火规则；仓库目前还没有。
- 依赖 10 席本地评估（`agx_agent evaluate fps54`）与原生运行环境；未安装、未运行。

## 使用

1. 解压；ZIP 根目录必须有 `agent.py`。
2. 按官方 SDK 教程 `agx-agent build/validate`，再 `evaluate fps54`。
3. 上传后等 admission `passed`，再选择版本；记录 F001 状态与 version ID。
4. 不要把空动作当成成绩。

## 未验证

- 未安装 SDK、未跑 10 席、未上传；无 admission/version/rank。
