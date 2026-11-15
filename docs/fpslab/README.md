# FPS Lab：源码、可信度与持续迭代入口

2026-11-15，独立实现 [PR #25](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/25)，从 PR #23 拆出。当前 `fpslab-approx-0.3` 可审阅源码已上传到 [tools/fpslab](../../tools/fpslab)，后续以本实现 PR/分支继续，合并后用关联的小 PR 迭代；#23 留作赛车评估和历史讨论，不需要先合并 #23 才能运行。

## 第一次运行

检出本 PR 分支，在仓库根目录：

```sh
cd tools/fpslab
python3 -m unittest discover -s tests -v
python3 server.py --port 8765
```

需要 Python 3.10+、无第三方默认依赖；Windows 可用 python 替代 python3。保持终端开启，打开 http://127.0.0.1:8765，仅访问自己电脑，并非全组云服务。macOS 有启动脚本；实际验证为 macOS arm64/Python 3.13，Windows/Linux 未独立验证。选训练场和“烟闪流程演示”，运行后查看回放和逐席导出。策略只运行可信代码，进程超时不是 OS 沙盒；此环境不是 AGX 参赛包。

## 进度、源码和详细参考

| 模块 | 现状 | 参考 |
|---|---|---|
| CPU 十席、爆破、观察/动作、快照与网页 | 已实现独立近似模型 | [源码 README](../../tools/fpslab/README.md) |
| 移动/分层/碰撞/视线/护甲/时钟 | 有局部真实数据校准，未与完整官方引擎对拍 | [0.2](../../tools/fpslab/docs/CALIBRATION-v0.2.md) |
| 六类投掷/烟闪、物品账本、分类音频 | 本地功能已接入，真实效果待校准 | [0.3 详细功能与来源](../../tools/fpslab/docs/FEATURES-v0.3.md) |
| 几何 | 三角网/BVH/扫掠/hash 接入口已做；完整原始资产缺失；Borgo/Nevaio 有场景基本体 | tools/fpslab/data/geometry |
| 测试和数据 | 69 本地测试通过；十席导出/快照/网页已检查；五图仅极短加载调用 | [验证](../../tools/fpslab/docs/VALIDATION-v0.3.md)、[证据](../../tools/fpslab/docs/evidence-v0.3.json) |
| CUDA / RL 训练器 | 尚未实现 | [CPU→CUDA→RL 验收路线](../rl/fpslab-plan-20261115.md) |
| 来源/版本 | 原始五图、官方 v2、同伴 v3.1、参数与 hash | [导入清单](../../tools/fpslab/IMPORT_MANIFEST.json)、[同伴材料用途](../../tools/fpslab/data/reference/peer-data-use-v03.json) |

PR #23 的 FPS Lab 设计、0.1/0.2/0.3 证据、失败反例与补数信息已迁入： [设计](../rl/fpslab-plan-20261115.md)、[校准](../rl/fpslab-calibration-20261115.md)、[最新功能](../rl/fpslab-features-20261115.md)、[AI 历史](pr23-ai-history.md)。旧材料中“源码未导入”是当时状态，当前以本页和导入目录为准。赛车实现不包含在本 PR。

## 十场归档与持续改进（必须执行）

**按 Zqqq-qq 明确要求，FPS 三人各自每新增十场本人参与、完整结束的比赛，必须归档最新参战代码、逐场实际版本及四份可用原始导出，完成一批可信度复盘。** 这是小组规范，不是教师逐项原文。十轮指十个唯一 match ID，不是游戏内十个小回合、十场胜局或平台十次调度；作废/失败/故障/不完整场另外保留状态，不混入健康胜率。

每场尽早下载，十场是必须清点复盘的节点，不是等到十场才采集；改码/打包/上传/启用立即留痕，不等批次。临近截止不足十场也归档。详见 [十场操作指南](ten-match-cycle.md)、[批次模板](BATCH_TEMPLATE.md)。

流程：实际代码/ZIP/平台版本 → 四份原件与完整性 → 按 match 去重/整场留出 → 分析误差与覆盖 → 明确假设/修改 → 回归及新对局验证 → 报告/AI/贡献。缺失和未知如实记录，不凑齐。多版本分开统计，同场多个组员不能当多个独立样本。原始私有日志/大文件放受限可取回存储，仓库记清单/hash/位置与必要摘要。

## 边界与迭代目标

新增 [cs2-web 固定提交参考与 AGX 数据校准边界](cs2-web-reference.md)：历史 AGX 缓存给出的提交号可在 apich/cs2-web 取回，但当前官方正文已省略该段；道具关联不证明完整引擎一致。仅作静态对照，最终仍按 AGX 规则与真实对局数据校准，本次没有移植第三方实现。

持续提升位置/速度误差、碰撞/可见性误报漏报、道具/武器/目标时钟及伤害/经济一致性，检验候选强弱排序是否对应 AGX。留出数据用于修正后必须改标校准集，下批补新留出。保留失败与模型漏洞，不用更多采样掩盖偏差。

**本地胜率不能替代 AGX 实测；模拟更可信不自动保证取胜，更不能承诺完美复刻或第一名。** 原始几何、音频/投掷/退款真实校准、完整官方合同/预算仍缺；CUDA、RL、模型导出及 AGX 验证分阶段验收。下载日志不等于已可训练，不从公开全知数据重造合法 observation，不把隐藏信息放进 actor。未授权不自动监控、训练或切换计分版本。

Zqqq-qq、HowseaonLink、Jun040504 负责 FPS 侧，具体认领待本人确认；FPS 局部 PR 同组审阅，涉及全局/跨游戏迁移仍按既有约定 @ 全组明确确认，未回复不是同意。进度、缺口与失败共享，执行[课程留痕指南](../recordkeeping.md)。
