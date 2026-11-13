# 赛车 Baseline 包

状态：2026-11-13 导入；**未上传 AGX、未运行、无 admission/version/rank**。

## 来源

- 仓库文件：[`baselines/racing/python-agent.zip`](../baselines/racing/python-agent.zip)（下载原名 `python-agent.zip`）。
- 由 QiuQiu-xuan 于 2026-11-13 从 AGX 赛车比赛页下载，原样存档。
- 大小：1,584,688 B；SHA-256：`1029B9B56FDE85E26FF4B0305A575C988D7897EAE30936434985CAF9C91A7C26`。

## 内容

| 文件 | 大小 | 说明 |
| --- | ---: | --- |
| `agent.py` | 89,521 B | 当前 AGX 网页高级 starter；`init(context)` / `act(observation)`；NumPy；从 `weights_dir` 读取 NPZ |
| `design.json` | 676 B | 当前网页 starter 车辆设计；`formula-v4-design-1`；`fuel_load_kg=12` |
| `plan.npz` | 1,492,544 B | 冻结规划表 |
| `mechanics.npz` | 1,541 B | 公开机械参数 |

## 与仓库其它赛车材料的关系

- 本包是**当前 AGX 网页 starter**，不是讲义 p.14–16 的 129 行 PDF 基线；后者见 [PR #2 分支的 `racing/pdf_driver.py`](https://github.com/Zqqq-qq/comp7608a-agx-assignment/blob/racing/pdf-stateful-candidate/racing/pdf_driver.py) 与 [PR #2](https://github.com/Zqqq-qq/comp7608a-agx-assignment/pull/2)。
- 两者设计不同：本包 `fuel_load_kg=12`；PDF 基线是 60。
- 本包依赖 `plan.npz` / `mechanics.npz`；PDF 基线不依赖 NPZ。
- 不是已训练或已调参策略，只是官方规则基线。

## 使用

1. 解压到临时目录，确认根目录四个文件齐全。
2. 在线参赛可直接走网页上传/服务器准入，不以安装本地 SDK 为前提；本地测试则按匹配 SDK 教程执行。`simulate` 使用参照车手，不能单独证明本包 act 能跑完整局。
3. 上传前不要把 `baselines/` 整个目录压进参赛包，只打四个文件。
4. 运行或上传按 [留痕指南](../docs/recordkeeping.md) 记录；实验编号先查重，不默认占用 R001。上传摘要、启用事件、逐场实际版本与结果分别保存。

## 未验证

- 未安装 SDK、未跑完整局、未上传；无 admission/version/rank。
- `design.json` 12 kg 与当前平台准入是否一致，待 SDK/平台检查。
