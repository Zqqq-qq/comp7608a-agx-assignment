# 外部 V22：原样候选与学习入口

2026-11-23，Zqqq-qq 提供 `submission_v22.zip` 并要求全组参考。**这是外部策略归档，不是本组 V3.3 的后继版本，不覆盖任何成员的现有策略，也不是本次新训练的模型。**

- [下载原样参赛 ZIP](submission_v22.zip)（GitHub 文件页点 Download raw）。只上传这个 ZIP；不要把本目录或整个仓库再压缩上传。
- [源码、文件大小、每文件 SHA-256、来源与平台证据缺口](manifest.json)
- [详细策略解读、三张截图的可信度与双线测试操作](../../research/external-v22-and-opponent-notes.md)
- [可复现检查脚本](check_package.py)、[实际检查结果](check-results.json)
- [作业版本清单](../../../experiments/versions/FPS_EXTERNAL_V22_20261123.md)

ZIP 126,467 B；SHA-256 `04d198a22a8fb1d9ca946958d0af5f9546817b28a670e68b98fff8febc03d94f`。包内 10 个 Python 文件均原样解出；文档、检查脚本和图片不在参赛 ZIP 中。

## 文件各做什么

| 文件 | 从代码能确认的职责 |
| --- | --- |
| `agent.py` | `init/act` 入口、购买、导航、交火、目标、短期记忆；含宽泛异常兜底 |
| `features.py` | 本包实际启用开关及地图范围；名称存在不代表默认启用 |
| `danger.py` | 分地图、阵营、空间格子的方向风险先验 |
| `walkgraph.py` | 压缩轨迹图与标准库解码器；运行路线规划仍保留高度信息 |
| `navfix.py` | 要排除的导航边 |
| `rat_corners.py` | 伏击点、扫视相关静态表 |
| `postplant.py` | 下包后退守与道具点位表 |
| `top_smokes.py`、`chokes.py` | 固定站位、角度、时窗的烟闪计划 |
| `ct_holds.py` | 防守锚点表；本包没有打开 `ct_holds` 开关，不能写成已生效 |

不要仅复制 `agent.py`：许多模块导入失败会退化为空表/关闭功能，未必直接报错，但行为已经不是完整 V22。保留全部 10 文件。

## 已知状态

用户报告本人已在新账号上传并使用；账号名、平台 submission/version UUID、启用回执及首场实际版本尚未提供，因此仓库记录为**用户报告、待独立核对**。本次 Codex 没有创建账号或操作 AGX，没有新增正式比赛或胜率结论。

原文件头署名 `o55man`，保留全部署名/注释；原作者链接、发布许可、轨迹表的生成原料与脚本尚未提供。不要在报告中把这套代码写成本组原创；若继续修改，另开派生目录，记录本 ZIP hash、来源 commit 和具体改动。

检查方式：`python3 fps/candidates/external-v22-20261123/check_package.py`。这只检查包完整性、导入与图解码，不证明官方准入或胜率。
