# COMP7608A · AGX Assignment

五人小组的 Formula Racing 与 Tactical FPS 策略、实验和报告仓库。

## 开始使用

```bash
git clone https://github.com/Zqqq-qq/comp7608a-agx-assignment.git
cd comp7608a-agx-assignment
git switch -c racing/your-name-first-change
```

当前仅建立协作与记录框架，尚未加入策略代码，也未验证游戏运行环境。先从 AGX 获取当前版本示例和开发文档，再填写各项目 README 的运行方法。

## 目录

| 路径 | 用途 |
| --- | --- |
| racing/ | agent.py、design.json 与赛车运行说明 |
| fps/ | agent.py 与 FPS 运行说明 |
| experiments/ | 实验模板、实验索引、结果与平台提交记录 |
| docs/ | 规则、协作、成员贡献和 AI 使用记录 |
| report/ | 按评分标准整理报告材料 |

## 每次迭代

1. 从最新 main 建立个人分支，例如 racing/braking-preview 或 fps/navigation。
2. 记录问题、假设和比较方案，再修改代码。
3. 复制 experiments/TEMPLATE.md，填写测试条件和真实结果；在 index.csv 增加一行。
4. 提交 Pull Request，说明行为变化、实验编号和结论，由另一位成员检查后合并。
5. 正式参赛时，在 submissions.csv 记录 Git commit、平台版本 ID、启用状态及排名结果。
6. 在 docs/ai-use.md 和 docs/contributions.md 追加相关记录。

没有实验结果时明确写“待验证”。失败和无提升的实验同样保留。main 初期用于搭建框架；策略加入后，合并前检查可运行性。仓库目前未启用强制分支保护。

## 时间与评分

依据 2026-11-12 提供的 Assignment Instructions，后续以课程正式更新为准。

- 组队登记：2026-11-12 至 2026-11-14，确认成员与 grading account。
- 比赛：2026-11-15 至 2026-12-15 23:59:59，北京时间（UTC+8）。
- Report 80：策略 20、迭代与 AI 使用 40、结果与反思 10、合作 10。
- Rank 20：每项有效排名结果保底 5，最高各 10。
- 上传并验证通过后，需要点击 Use this version in competition。
- 截止前确认登记账号在两项比赛都有有效排名结果。
- 报告单独提交时间与格式尚需从 Moodle/正式公告核实。

详见 [规则笔记](docs/rules.md)、[协作方式](CONTRIBUTING.md) 和 [报告提纲](report/outline.md)。
