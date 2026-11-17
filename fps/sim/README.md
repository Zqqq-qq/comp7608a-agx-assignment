# fps/sim：本地仿真器（第三方导入）

本目录存放**仿真/评估工具**，不是参赛包（参赛包在 `fps/candidates/`），也不是官方分发包
（官方 kit 在 `baselines/`）。

## `fpssim-release/`（2026-11-17 导入，版本 (4)）

| 项 | 值 |
| --- | --- |
| 来源 | 组员转交的微信文件 `fpssim-release(4).tar.gz`（2026-11-17 18:47 收到） |
| 压缩包 SHA-256 | `87635c5f42df0ac9bd0dbcbc6592a2597146587901baf0b8aa7189fa468aaddb` |
| 大小 | 369 KB；解包 **101 文件、约 1.16 MB** |
| 形态 | Python + NumPy（CPU 仿真）+ CUDA C++（GPU 仿真，`load_inline` 即时编译） |
| 许可与出处 | 见包内 `NOTICE`：移植自 [cs2-web](https://github.com/apich/cs2-web)（commit `e0e7e858`，作者许可）；`gpusim/` 是同一批模块的 GPU 移植；不含 Valve 地图资产 |
| 我们的核对 | **只做了内容清点与 hash 记录**；**未复跑**其 `validate/`，未独立验证保真度声明 |

## 三版演进

| 版本 | 收到时间 | 变化 |
| --- | --- | --- |
| (1) | 16:32 | 首版：CPU 仿真器 + 校验脚本 |
| (2) | 17:59 | **修声音**：新增 `tools/audio_{beep,extract,fit}.py`；`sounds` 交付在 12 场私有日志上 137,526/137,526 一致；脚步 F1 0.67–0.76、84–89% 在 ±1 tick 内 |
| **(4)** | **18:47** | **加 GPU 仿真**：新增 `gpusim/`（25 个手写 CUDA 内核、`load_inline` JIT、批量 `GpuSim`）与 5 篇 `docs/gpu_*.md` |

本目录收录 **(4)**，它包含 (1)(2) 的全部文件。

## 它声称的能力（原 README，未经我们独立复核）

### CPU 版（`fpssim/`）

| 模块 | 声称 | 证据 |
| --- | --- | --- |
| 经济/结算 | exact | 22,873/22,873 现金交易 |
| 命中体积/伤害 | exact | 4,226/4,226 命中 |
| 武器状态机 | exact | 约 2,000 万字段比较 |
| Dust2 穿透 | exact | 1,049/1,049 子弹 |
| 弹道散布 | 分布一致 | 8,931 发 KS 检验 |
| 移动 | 近似 | 白盒图 97–98% 的 3-tick 块一致；Dust2 98% < 1 cm |
| 后坐/瞄准惩罚 | tick 级 | 99.6–99.85% |
| **可见性** | **exact（Dust2/Mirage）** | dust2 0.999999、borgo 0.99997、nevaio 0.99992、molo 0.99971、Mirage 0.99996 |
| 观测/事件可见性 | 近似 | 逐席事件 `views` 0.9965 |
| **声音** | 交付 exact；发射器近似 | 交付 137,526/137,526；脚步 F1 0.67–0.76 |

### GPU 版（`gpusim/`）

- **25 个手写 CUDA 内核**（`grenades_cuda` 8、`move_kernels.cu` 6、`rounds_cuda` 8、`ray` 2、`shoot` 1），约 3,000 行 CUDA C++；
- 通过 `torch.utils.cpp_extension.load_inline` 即时编译，其余用向量化 PyTorch；
- `GpuSim(map, E=16384, device='cuda')`：一次跑上千场比赛；
- 每个模块都有与 CPU 版的 parity 测试；端到端"同种子同动作 0 差异"（4 场 Dust2 × 12,000 决策，另加 Mirage/Borgo/Nevaio 短程）；
- 吞吐（作者工作站 GPU、随机动作、含手雷与碰撞）：Nevaio 约 **1.06M env-decisions/s**，另一图约 0.45M。

## 我们本机能否跑 GPU 版

| 需求 | 本机 |
| --- | --- |
| torch + CUDA | ✅ `torch 2.11.0+cu128`，`cuda.is_available()==True` |
| GPU | ✅ RTX 5060 Ti（sm_120，16 GB） |
| nvcc（`load_inline` 必需） | ✅ `CUDA v12.8` 在 PATH |
| 网格资产 | ❌ 不在包内（Dust2 来自 cs2-web、Mirage 需按 Awpy 条款重建） |

**显存 16 GB** 对 `E=16384` 可能偏紧（作者用 R6000 级别卡），首次尝试建议 `E=1024/2048` 起步。

## 对我们工作的意义

F006 §8.1 记录过阻塞点：用本仓库 FPS Lab 的 2.5D 几何重建"看得见/看不见"时，mirage 召回 0.00、borgo 0.46。

这份仿真器给出另一条路：

1. **观测重建**：用它 `visibility.py` + 真实三角网格逐帧判定可见性，声称与平台 `frames` 的 `vis` 位图一致率 0.9997–0.999999 → 可重建任意席位观测，打开"模仿强手"；
2. **训练环境**：GPU 版若在本机跑通，可把训练从 CPU 仿真（约 2,000 步/s）换到 GPU 批量（理论百万级决策/s），这是数量级提升；
3. **评估参考**：与 FPS Lab 交叉验证同一策略，减少"实验室成绩 ≠ 平台"的风险。

## 未随包提供的数据（需按原 README 自备）

- `fps_data/data/static/static_<map_id>.json`：公开回放的 `static`；
- `fps_data/ref/assets/*.f32` / `*.u8`：Dust2 为 cs2-web 资产；Mirage 用 `tools/mirage_awpy_fetch.py` 从 Awpy 公开数据重建（声称与平台网格字节一致、73,152 面）；
- `fps_data/fps_platform/kit/agent/agent.py`：官方基线；
- `fps_data/data/rec/<job>/`：公开回放，仅 `validate/` 需要。

**这些资产未经许可确认不要提交进本仓库。**


## 我们跑过的校验（2026-11-17）

数据准备（全部来自公开接口，**未入库**）：`fpssim_data/data/static/static_{molo,nevaio,borgo,mirage}-*.json`、
`fpssim_data/data/rec/{a4ceca9f,99338ada}/{static.json,events.jsonl}`。

| 检查 | 命令 | 结果 | 判定 |
| --- | --- | --- | --- |
| 移动解析解（nevaio） | `python -m validate.movement_smoke static_nevaio-r3-v54.json` | 稳速 **4.0958**（=5.461×0.75）、松手 1 s 后 **0.0**、撞墙停在 **8.3**（期望 8.3）、坡顶 **2.4001**（ramp z1=2.4） | ✅ 全部对上 |
| 移动解析解（borgo / molo） | 同上 | 撞墙 4.3 / 9.3、坡顶 0；但脚本按 nevaio 的箱子与坡道位置写死 | ⚠️ 脚本不适用，非仿真器问题 |
| 静态射线 vs 开火端点（nevaio） | `python -m validate.los rec/a4ceca9f` | 618 次开火；无命中样本 218：**94.0% < 0.05 m**、96.3% < 1 m，**中位误差 1.4e-14** | ✅ 几何一致 |
| 静态射线 vs 开火端点（molo） | `python -m validate.los rec/99338ada` | 1387 次开火；无命中样本 626：**84.7% < 0.05 m**、93.5% < 1 m，**中位误差 1.6e-14** | ✅ 几何一致 |
| **可见性复核** | `python -m validate.visibility <job> 0 1 1 <out>` | **无法运行**：`validate/visibility.py` 依赖 `tools/vis_pairs.py` 与 `tools/grenade_extract.py`，**两者不在发布包内** | ❌ 阻塞 |

**结论**：移动与静态几何在本机复现良好（射线端点中位误差 ~1e-14）；但**其最关键的可见性声明，当前发布包无法自证**——
需要作者补上 `tools/vis_pairs.py`、`tools/grenade_extract.py`（以及可选的 `tmp/gren/<job>.json` 生成步骤）。

## 使用建议

1. 先跑 `validate/movement_smoke.py`、`validate/los.py`（只需 static JSON，不需要网格资产）；
2. 再尝试 `gpusim` 的 parity 测试（`gpusim/test_move.py` 等），确认本机能编译并跑通；
3. 复核通过前，不要把它的结论当作"我们的观测重建已经解决"。

## 版本记录

| 包 | 收到时间 | SHA-256（tar.gz） | 是否入库 |
| --- | --- | --- | --- |
| (1) | 2026-11-17 16:32 | `c5e8bc9fdf76e4a404c1a80b237a49039c345ea866aad6c713c718d3b54325d2` | 已被 (4) 取代 |
| (2) | 2026-11-17 17:59 | `32476fbdbe9d9f6b836e80e28584d48c23dafb9021d6041b613fb6927414c28f` | 已被 (4) 取代 |
| **(4)** | **2026-11-17 18:47** | **`87635c5f42df0ac9bd0dbcbc6592a2597146587901baf0b8aa7189fa468aaddb`** | **本次入库** |
