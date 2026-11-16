# R006：v6 DNF 修复（v7）

## v6 DNF 事实

v6 的 4 次 DNF 全部在 **qualifying**，lap0：

| 对局 | 赛道 | 退赛点 | n | 旧保护是否覆盖 |
|---|---|---|---:|---|
| a014a6f1 | crossover | s=5483.8 | -6.82 | 否（旧 5300–5450） |
| b6ca7963 | crossover | s=5484.4 | -6.83 | 否 |
| 6fae3afd | crossover | s=5640.6 | +4.57 | 否 |
| e53561eb | highland | s=6601.5 | +8.86 | -0.2 偏置不足 |

v6 不是“每局都退赛”：8fc99b1b P3、90af4a76 P3、72f479cc P1、0bd2bf7a P5 都完赛；但 DNF 都发生在 qualifying，所以看起来“连一圈都跑不完”。

## v7 修复

- 恢复标准 setup：fuel12 / ballast40 / wing20-22 / radiator0.7；
- crossover 保护范围 **5250–5700**（覆盖 5484/5640），`|n|>2.5`，gain 0.8，cap 0.9；
- highland 起跑 `s>6400 or s<100`，`|n|>3.5` 额外回正 0.25；
- 保留 v5 的 dry 两种干胎兜底。

## 平台

- bundle `02e3b79b-de83-4379-aab2-59e62c70730f`
- version **7** / `ed5e9e0a-49d3-448b-909a-a5cfa155b58c`
- admission **passed**
- ZIP sha256 `8424ff72…`
- 下一轮 2026-11-16T10:00:00Z（18:00 +08:00）

## 边界

CPU model 没有 wall collision/damage；DNF 前的模型会先发散，不能证明撞墙是否消失。v7 的最终验证仍是平台的 highland/crossover 对局。
