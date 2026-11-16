# R002 证据目录

本目录保存 2026-11-15 赛车 gpusim 十局对拍的**小结果与可复用策略模块**，不保存原始日志。

## 包含

- `matches_summary.json` / `matches.csv` / `validation_results.json`：10 局摘要、设计/赛道检查。
- `replay_early.json` / `replay_results.json`：前 5 s 与全程逐动作回放误差。
- `calibration_*.json`：shift/抓地/launch 校准网格。
- `highland_*.json`：highland 起跑边界与转向偏置扫描。
- `pit_strategy.py` / `test_pit_strategy.py`：干地两种干胎兜底 + 6 个单测。
- `start_assist.py` / `test_start_assist.py`：highland 起跑 -0.2 转向偏置 + 5 个单测。
- `SOURCES.md`：原始 `training.jsonl` 的 hash、大小、来源包身份。

## 不包含

- 原始 `training.jsonl`（约 260 MB，本人席位逐拍数据）、`static.jsonl`、`events.jsonl`。
- 第三方 gpusim 原包；按 README 从 AGX 获取同 hash 原件。
- 平台账号/凭据/回放大文件。

## 复现

- 策略模块单测：`python -m unittest discover -s experiments/evidence/R002 -p "test_*.py" -v`
- 回放/校准脚本因含本机路径未入库；按报告 §2 的 observation/action 映射与 `SOURCES.md` 的 match id 重新生成即可。
- 报告中的结论均为 CPU 参考模型结果；CUDA `fsim` 未编译/未运行。