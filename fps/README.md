# Tactical FPS

资料状态（2026-11-13）：已有官方本地优化工具包与五张地图入口，见 [资源说明](RESOURCES.md)。已检查下载内容，尚未在本机运行该工具包。先前的最小协议包见 [BASELINE.md](BASELINE.md)，与新工具包分开保存。

## 本人最新反馈候选（2026-11-17）

[V3.3 / v3.3-171642](candidates/v3.3-171642/README.md)：基于本人V3.2及最新十场反馈，改进合法包区停车安包、远距交火反应式移动。[F008诊断与验证](../experiments/F008.md)。本地已检查，尚未AGX上传/准入/启用或获得新成绩；不是同伴路线的“全仓统一最新版本”。

## 最新官方资源

- [FPS 工具包 ZIP](https://agx.cool/docs/schema/kits/agx-fps-kit.zip)
- [FPS 地图数据与可视化](https://agx.cool/docs/schema/maps/fps.html)
- [用途、包内容、使用顺序与验证边界](RESOURCES.md)

## 文件

- 新候选源码与独立参赛ZIP见 `candidates/v3.3-171642/`；官方原件仍在baselines。

## 环境与运行（待验证）

- 平台/环境版本：
- Python 版本与依赖：
- 安装命令：
- 单场运行命令：
- 批量评估命令：

## 优先事项

1. 原始示例跑通，记录 F001 基线，获得正式有效排名结果。
2. 检查导航、卡住恢复、武器使用、连续安包和拆包。
3. 比较瞄准、掩体、购买、支援与转点策略。
4. 在 Dust2、Mirage、Borgo、Molo、Nevaio 及攻守两侧复核。

主指标使用团队胜负平或回合表现；击杀等仅作为诊断指标。
课程五人小组不等于游戏固定五人队，组队与匹配机制需核实。
策略只能使用合法 observation；回放全知视角不能当作输入。

## 外部 RL 经验参考

准备研究 RL 的成员请看 [本赛项迁移路线](rl-roadmap.md) 与 [坦克 RL 复盘详细解读](../docs/rl/tank-lessons-and-transfer.md)。这些是待验证方案，不是已经训练或获得的成绩。
