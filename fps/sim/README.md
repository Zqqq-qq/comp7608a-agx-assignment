# fps/sim：本地仿真器（第三方导入）

本目录存放**仿真/评估工具**，不是参赛包（参赛包在 `fps/candidates/`），也不是官方分发包
（官方 kit 在 `baselines/`）。

## `fpssim-release/`（2026-11-17 导入）

| 项 | 值 |
| --- | --- |
| 来源 | 组员转交的微信文件 `fpssim-release(1).tar.gz`（2026-11-17 16:32 收到） |
| 压缩包 SHA-256 | `c5e8bc9fdf76e4a404c1a80b237a49039c345ea866aad6c713c718d3b54325d2` |
| 大小 | 176,438 B（解包 61 文件、约 563 KB） |
| 形态 | 纯 Python + NumPy，无二进制、无地图资产 |
| 许可与出处 | 见包内 `NOTICE`：移植自 [cs2-web](https://github.com/apich/cs2-web)（commit `e0e7e858`，经其作者许可）；武器数值来自 CS2 数据；不含 Valve 地图资产 |
| 我们的核对 | **只做了内容清点与 hash 记录**；**未独立复跑**其 `validate/` 脚本，未验证其保真度声明 |

### 它声称的能力（原 README，未经我们独立复核）

- 复现裁判规则：5v5 爆破、MR12、60 Hz 物理、20 Hz 决策；
- 逐模块对齐公开回放：经济 22,873/22,873、命中体积 4,226/4,226、Dust2 穿透 1,049/1,049；
- **可见性**：dust2 一致率 0.999999、borgo 0.99997、nevaio 0.99992、molo 0.99971、Mirage 0.99996；
- **观测与事件可见性**：逐席事件 `views` 一致率 0.9965、schema 合法。

### 与我们工作的关系

F006 §8.1 记录过我们的阻塞点：用本仓库 FPS Lab 的 2.5D 几何重建"看得见/看不见"时，
mirage 召回 0.00、borgo 0.46，因此无法做"从公开回放重建观测再模仿"。

这个仿真器给出的路线不同：**用它自己的 `visibility.py` + 真实三角网格**得到逐帧可见性，
声称与平台帧的 `vis` 位图一致率接近 1。若复核成立，则：

1. 可用它重建任意席位的观测（含 `visible`/`parts`），推进 F006 的"模仿强手"；
2. 可把它当作**评估参考**：与 FPS Lab 交叉验证同一策略，减少"实验室成绩 ≠ 平台"的风险。

### 未随包提供的数据（需要时按原 README 自备）

- `fps_data/data/static/static_<map_id>.json`：来自公开回放的 `static`；
- `fps_data/ref/assets/*.f32` / `*.u8`：Dust2 为 cs2-web 资产、Mirage 需用 `tools/mirage_awpy_fetch.py` 从 Awpy 公开数据重建（声称与平台网格字节一致、73,152 面）；
- `fps_data/fps_platform/kit/agent/agent.py`：官方基线；
- `fps_data/data/rec/<job>/`：公开回放，仅 `validate/` 需要。

**这些资产不要在未确认许可前提交进本仓库。**

### 使用建议

- 先跑 `validate/` 里成本最低的两项（`movement_smoke.py`、`los.py`）确认环境可用；
- 再用 `validate/visibility.py` 在 Dust2 上复现其一致率（它需要重建网格，成本较高）；
- 复核通过前，不要把它的结论当作"我们的观测重建已经解决"。
