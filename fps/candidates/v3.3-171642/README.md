# V3.3：本人最新十场反馈驱动的 V3.2 后继候选

显示版本 **V3.3**，不可变身份 **v3.3-171642**。本地已检查，**尚未上传、准入、启用或取得 V3.3 的 AGX 成绩**。它不等同于 PR #34 早期历史目录 `v3.3`；也不覆盖同伴 v6/v7 等独立路线。

## 给提交者

1. 使用本目录 [AGX-FPS-V3.3-171642.zip](AGX-FPS-V3.3-171642.zip)，原样上传 FPS 赛事；不要压整个仓库。
2. ZIP 根目录仅 `agent.py`，不需赛车的 design/NPZ，不需本地 SDK、GPU 或模型文件。
3. 检查平台验证结果，再选择 **Use this version in competition**；保存 bundle/submission/version ID 和启用时间。此文不表示这些步骤已完成。
4. 对局实际版本以日志 metadata 的 version/source hash 为准。每场留索引，每十场采集参战原包与四类数据；失败/缺失也记录。
5. 下载副本：`/Users/sschy/Downloads/AGX-FPS-V3.3-171642.zip`。若异常，可切回保留的 V3.2 包；不要覆盖旧包或只改标签。

ZIP：8239 B；SHA-256 `d118f468d5623bb0de2c4da5c5e816f33359e378409ed507fe0ea74ab7a0d92e`。完整参数、源码和版本身份见 [version.json](version.json) 与 [F008 版本清单](../../../experiments/versions/F008-V3.3.md)。

## 改了什么，为什么

- **到达合法包区就利用机会**：V3.2 先按回合/席位选 A/B，只在所选点中心的小圆内请求安包。日志出现携包穿过 B 区仍赶往 A 的片段。现在读取本人合法 observation 的 `map.plant_zones` 多边形与高度，进入任一合法区后先停车，落地且速度 ≤ 0.09 m/s 才请求安包；原有连续安包/拆包、当前武器槽优先级保留。选择后保留该目标至回合重置，避免刹车漂出边缘又切回另一点。缺多边形时仅退回旧保守圆，不能把退回圆当作官方精确几何。
- **远距交火改为反应式移动**：取消无条件 12 tick 瞄准/24 tick 横移周期。远距未受伤且武器可用时制动瞄准；近距、受伤、换弹或切枪期间仍横移。对齐且武器时钟许可时，制动过程仍请求还击，不引入“必须完全静止才开火”。原有射程、容差、购买、声音、导航参数不另行调优。

预期减少不必要绕行与无压力时的移动开火；**是否提高命中、存活和胜率均待 AGX 实测**。停车可能更易被命中，包区边缘可能缺掩体，刹停距离也需校准。没有宣称学会烟闪、精确碰撞或修复所有卡路。

## 数据与检查

十场公开结果 5 胜 4 负 1 平；仅六场取得本人日志并通过 hash 确认为 V3.2，四场不能靠当前版本倒填。六份日志共 218,223 次输入；49 项本地用例通过；五图 quick 模式检查无策略异常；ZIP 隔离导入/init/90 次合法输入通过。所有数据都已用于诊断，不是留出测试。

固定旧输入回放：742 → 216 次“开火且请求移动”，开火 988、安包 420、拆包 200 次请求不变。这不等于真实速度下降或新轨迹成功率。32 次错选包点片段改为停车，但旧轨迹继续高速经过，不能因此增加虚构安包次数。

详细依据、失败检查、风险和下一轮对照见 [F008](../../../experiments/F008.md)。原始日志仍在受限本地归档，未装入 ZIP 或 Git。

## 构建、复现与消融

仓库根目录运行（Python 标准库，无额外依赖）：

```sh
python3 fps/candidates/v3.3-171642/build.py
python3 -m unittest discover -s tests/v33_latest10 -p 'test*.py' -v
python3 tests/v33_latest10/analyze_archive.py --archive /path/to/2026-11-17-latest10 --out /tmp/diagnosis.json
python3 tests/v33_latest10/replay_archive.py --archive /path/to/2026-11-17-latest10 --out /tmp/replay.json
python3 tests/v33_latest10/check_site_opportunities.py --archive /path/to/2026-11-17-latest10 --out /tmp/site.json
```

`build.py` 校验官方 v2 ZIP，再将保留的 BaselineV2 与 `changes.py` 合成单文件；源码必须匹配清单 hash。定制参数须另存新候选及新 ZIP/hash，不修改本冻结件。完整默认 `CONFIG/PARAMS/AUTOMATIC` 在清单；`site_opportunities=False` 关闭包区改动；`reactive_mobility=False` 恢复周期横移；两项都关时六份日志逐值复现 V3.2。回放工具在内存临时切换，不改冻结包。

[源码](agent.py) / [改动层](changes.py) / [版本清单](version.json)。来源：PR #34 的 V3.2；公开数据归档 PR #48（36/40，不伪称齐全）；官方 FPS 文档及日志中的合法 map，详见 F008。
