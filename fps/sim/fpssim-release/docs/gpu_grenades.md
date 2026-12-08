# GPU 道具 / 手雷 (gpusim/grenades.py, gpusim/grenades_cuda.py)

`fpssim/grenades.py::GrenadeSystem` 的批量 GPU 版：E 局并行，CUDA C++（torch `load_inline`，扩展名 `fpsgren`）+ torch，没有 Triton。
物理全部 float64，nvcc 带 `-fmad=false`，运算顺序逐步对应 CPU 版，所以对拍是逐 tick 的数值一致（见下）。

## 接口

```python
from gpusim.grenades import GpuGrenades, KINDS            # KINDS = tables.UTIL_IDS 顺序: he, flash, smoke, molotov, inc, decoy
G = GpuGrenades(map_static, mesh_or_none, E, device='cuda', P=24, S=12, F=12, D=12, C=40, NC=60, NI=4)
#   Dust2: map_static = static json 的 map 字典, mesh_or_none = fpssim.trimesh.TriMesh;  白盒图: mesh_or_none=None, 用 map_static['boxes']
th = G.handle_throw(state, action, tick_mask=None)     # live tick 里, 移动之后、step 之前; 逐席位按座位序 (和 Arena 一致)
ev = G.step(state, tick=None, live_mask=None)           # 每个 live tick 一次: 弹道、引爆、烟/火/诱饵、HE/火伤害、闪光
b  = G.smoke_blocks(p0[R,3], p1[R,3], env_idx[R], tick) # bool[R]; tick = int 或 [E] 张量
G.carve_bullet(p0[R,3], p1[R,3], env_idx[R], tick)      # 每发子弹 (眼 -> 弹道终点), 在 step 之前; 同一局内按行序处理 (= CPU 调用序)
G.clear(env_mask=None)                                  # 新回合: 清空弹道/烟/火/诱饵/prime
G.smoke_spheres(tick), G.snapshot(e), G.add_smoke(env_idx, pos, created, expires=None)   # 调试 / 测试辅助
```

`state`（SPEC 名字的张量字典，原地读写；dtype 和连续性会检查）:

| 键 | dtype | 用法 |
|---|---|---|
| x y z vx vy vz yaw pitch `[E,10]` | f64 | 读 (投掷用移动后的状态) |
| crouch alive `[E,10]` | bool | 读；`alive` 被 HE/火杀死时写 False |
| hp armor `[E,10]` | f64 | **写** (HE/火/诱饵伤害，绕过护甲，`armor` 不变) |
| blind_until blind_start throw_ready `[E,10]` | i32 | **写** (闪光: 只在 `tick+ticks > blind_until` 时更新两者；投掷: `throw_ready = T+24`) |
| nades `[E,10,6]` | i32 | **写** (投出一个减 1)，列序 = `tables.UTIL_IDS` |
| death_tick `[E,10]` (可选) | i32 | 被杀时写当前 tick |
| tick `[E]` | i32 | `tick=None` 时的时钟 (GpuSim 的批时钟 `gtick`) |
| protection_until `[E,10]` (可选) | i32 | 缺省不保护 (Arena 也没有这个字段) |

`action`: `throw_kind` (-1 无, 0..5 = KINDS 下标), `throw_state` (0 idle, 1 prime, 2 release, 3 cancel), `throw_mode` (0 full, 1 lob, 2 drop)，`[E,10]` 任意整型。
状态机语义同 CPU (docs/grenades.md "Throw state machine"): prime 需要 count>0；release 必须晚于 prime 的 tick，在 `tick >= throw_ready` 的第一个 tick 投出
(之前一直挂起)；cancel / 死亡丢掉 prime；弹道表满时 prime 被消耗但不投也不扣库存。

`handle_throw` 返回 dict: `th_flag [E,10]` (本 tick 投出)、`th_kind`、`th_slot`、`th_id`、`th_pos [E,10,3]`。
`step` 返回 dict (张量，下一次调用前有效):

| 键 | 形状 | 含义 |
|---|---|---|
| ev_bounce / ev_bounce_pos | [E,P] / [E,P,3] | 本 tick 的 bounce 事件 (P = 弹道槽；槽号不是稳定 id，用 `G.g['pr_id']`) |
| ev_det, ev_det_id, ev_det_kind, ev_det_pos | [E,P] | 0 无；1 detonate；2 无事件移除 (飞行 >720 tick / 非有限)；3 fire_failed；4 fire_started；`ev_fire_cells` 起火格数 |
| ev_fire_ext, ev_decoy_pulse, ev_decoy_exp | [E] | 火被烟全部熄灭次数 / 诱饵脉冲数 / 诱饵到期爆炸数 |
| ev_flash_n, ev_flash_dur | [E,10] | 被闪光次数 / 最长致盲 tick (blind_* 已写回 state) |
| ev_dmg, ev_hits | [E,10] | 道具伤害合计 (hp) / 次数 (已从 hp 扣除) |
| ev_killer, ev_kill_kind | [E,10] | 被道具杀死的座位: 凶手座位 / 道具种类，其余 -1 |

**击杀的接口约定** (`GpuSim.tick` 已按此使用): `step` 在伤害把 hp 降到 <=1e-9 时置 `hp=0, alive=False, death_tick`，并写 `ev_killer`；
其余死亡副作用 (掉武器/炸弹、取消目标、击杀奖励、CT 加成) 由回合模块 `Rounds.kill_pass(alive_before, ev['ev_killer'])` 完成。
这样同一 tick 内后面的爆炸/火看到的是已死亡的玩家，和 CPU `_damage -> _kill` 的立即生效一致。

## 张量布局和容量

每局: 弹道 `P`=24 (CPU 上限 40)、烟 `S`=12 (CPU 40)、火 `F`=12 (同 CPU 12，满了淘汰最老的)、诱饵 `D`=12 (CPU 20)、每烟弹孔 `C`=40 (CPU 子弹弹孔
上限 30)、每火格 `NC`=60 (同 CPU)。合法库存 (每人最多 4 个道具，每种 1 个，闪光 2 个) 下烟 / 诱饵最多 10，所以 S/D 不会满；弹道同时在空中超过 24 个才会触发
"弹道表满" (和 CPU 把 `MAX_PROJECTILES` 设成 24 时行为一致，测试里这样对拍)。所有表按创建序号 (`*_serial`) 取列表序，淘汰最老。
显存 (E=16384) 约 0.4 GB。

## 实现

* `advance_k` (每个弹道一线程): 2 个 1/120 s 子步、重力半步、7 射线扫掠 (r=0.06)、反射 x0.45、静止判定。弹道之间互不影响，所以可并行。
* `ign_rank_k` + `ign_pre_k`: 本 tick 落地起火的燃烧弹，62 个候选火格 (LCG 序列每个候选抽两个数，与是否保留无关，所以第 i 个候选可以独立重放) 由
  `E*NI*64` 个线程并行探测地面和视线；`NI` = 每局每 tick 并行处理的起火数 (4)，超出的走串行回退 (同一个 `ign_candidate` 函数，`NI=0` 即全部串行，测试覆盖)。
* `effects_k` (每局一线程，严格按 CPU `step` 的顺序): 烟/弹孔过期 -> 火过期 -> 火伤害 (12 tick 一次) -> 诱饵 (逆序) -> 弹道 (逆序) 引爆
  (HE: 弹孔 + 伤害，闪光，烟，火，诱饵)。`extinguish` 只在烟创建和起火时调用 (CPU 每 tick 的 `_extinguish` 在其他时刻只剩过期过滤)。
* `smoke_blocks_k` (每个查询一线程)、`carve_k` (每局一线程，局内按行序): cs2-web `segmentIntersectsSmoke` 和弹孔逻辑 (bloom 半径、explosion / bullet 弹孔、5 点采样)。
* 世界: Dust2 = float64 三角形 Moller-Trumbore (与 `TriMesh.intersect` 同式，双面、`t in [0,1]`、`|a|>1e-12`)，BVH 用 float32 盒 (外扩 2 mm，保守)；
  白盒图 = `BoxContact` 解析模型 (float32 箱体、台阶坡道、地面 -0.002、界内) 逐字移植。视线 `clear_sight` 用提前退出的 any-hit (结果与 CPU "最近命中 >= L-0.03" 等价)。

## 对拍 (gpusim/test_grenades.py，逐 tick 锁步，CPU GrenadeSystem 与 GPU 输入完全相同)

每 tick 比较: 每个弹道的位置/速度/静止/弹跳数/起火标志，bounce / detonate / fire_started / fire_failed / flash / hit / decoy / 熄火事件，投掷事件，
烟 (位置、创建/过期、每个弹孔的类型/几何)、火 (格子位置、过期、下次伤害 tick)、诱饵，玩家 hp/armor/alive/blind/throw_ready，`smoke_blocks` 查询。

场景 (每种都在 Dust2 + nevaio + borgo + molo 上跑，CPU 与 GPU 完全同输入):

| 场景 | 内容 | 结果 |
|---|---|---|
| fuzz | 每图 32 局 x 1400 tick。10 名玩家取自录像位置或聚成一团 (半径 1-9 m)，随机库存，随机 prime / release / cancel / 模式 / 道具种类 (含非法和不匹配的)，随机移动和转向，随机子弹 (80% 瞄向烟)，每 tick 随机 `smoke_blocks` 查询，每 30 tick 比一次完整的可见性 | 4 图 **0 处不一致** |
| stack | 每图 40 局 x 1000 tick。先扔烟再从同一点扔 HE / 燃烧弹 / 闪光，玩家聚在落点周围，子弹瞄向烟 (HE 弹孔、火被烟熄灭、闪光致盲、HE 伤害) | 4 图 **0 处不一致**；`NI=0` (串行起火回退) 的 dust2 再跑 24 局 **0** |
| rec | 录像里 136 次真实投掷 (dust2 47 / nevaio 27 / borgo 47 / molo 15；20 次投掷 tick 有精确帧，其余投掷者状态为相邻帧插值) 从投掷者状态重放 1400 tick，其他玩家取同帧位置 | **0 处不一致** |
| burst | 10 人带满库存 (HE、2 闪、烟) 连续投掷，冷却 24 tick、挂起的 release | 4 图 **0 处不一致** |

覆盖 (dust2 fuzz 一次): 32 局共投出 546 个道具，bounce 1069、detonate 508、起火 141 / 起火失败 34 / 被烟熄灭 15、诱饵爆炸 61、闪光 165 次、HE 命中 65 /
火命中 268、45 名玩家被杀；子弹弹孔 2407 + 爆炸弹孔 11 (stack 里每图 43-44)；`smoke_blocks` 查询 24 万次 (其中 16.7 万次为真)。
数值误差: 弹道位置最大 2.8e-14 m、速度 3.6e-15 m/s、火格 2.8e-14 m、投掷出生点 4.4e-16 m (CUDA double 的 `cos/sin` 与 libm 的 1 ulp 差)，
所有离散量 (反弹次数、引爆 tick、起火格数、命中、致盲 tick、弹孔数) **逐 tick 完全相同**。

集成 (`gpusim/test_grenades_sim.py`，真实 `GpuSim`，随机买道具 + 随机 prime/release/cancel + 移动射击，每个决策检查 hp/alive/nades/death_tick 一致): nevaio 64 局 x 360 决策
(投出 1897 个道具、34 次击杀经 `Rounds.kill_pass` 处理、`sim.visibility()` 带烟运行) 和 Dust2 32 局 x 300 决策 (871 个道具、20 次击杀) 都通过。
这是崩溃 / 一致性测试，数值对拍见上。

复现 (服务器 `sim/` 下，每个后台跑): `python3 -m gpusim.test_grenades --mode fuzz|stack|rec|burst|bench --map <id> [--E N] [--ticks T] [--vis-every K]`；
`GG_NI=0` 强制串行起火回退。

## 吞吐 (1 张 R6000，`--mode bench`: 随机 prime/release、E/5 发子弹、每局 20 次 smoke 查询，一个 tick = 全部)

压测里每局约 5 个道具 / 600 tick，比真实对局 (约 30 个 / 7000 tick) 稠密，仍在空中的弹道 E=4096 约 800、E=16384 约 3200，另有 600 / 2300 个烟、1000 / 4200 个火、600 / 2300 个诱饵。

| 地图 | E | `handle_throw` | `step` | `carve_bullet` (E/5 发) | `smoke_blocks` (20 次/局) |
|---|---|---|---|---|---|
| Dust2 | 4096 | 0.55 ms | 3.5 ms | 0.27 ms | 0.15 ms |
| Dust2 | 16384 | 0.65 ms | 4.0 ms | 0.30 ms | 0.21 ms |
| nevaio (白盒) | 4096 | 0.46 ms | 1.1 ms | 0.29 ms | 0.16 ms |
| nevaio (白盒) | 16384 | 0.51 ms | 1.5 ms | 0.29 ms | 0.24 ms |

`step` 的耗时由弹道推进 (`advance_k`，2 ms 左右：每个弹道 2 个子步 x 7 条射线的 float64 BVH 查询，R6000 的 FP64 是 1/64 速率) 和起火格探测
(`ign_pre_k`，约 0.8 ms) 决定，基本与 E 无关 (延迟受限)。没有道具在飞的局几乎不花时间 (`effects_k` 只剩过期检查)。
优化记录: 起火探测并行化前 `step` 为 9-12 ms (单线程串行 62 个候选 x 2 次 BVH 查询)；白盒箱体测试加线段包围盒剔除后 6.5 / 13.3 ms 降到 1.1 / 1.5 ms。

## 已知差距和假设

* Mirage 没有网格也没有 `boxes`，`GpuWorld` 不支持 (范围外)。
* prime / release 规则沿用 CPU 版的假设 (录像里没有动作，见 docs/grenades.md)；HE / 火绕过护甲 (`HE_BYPASS_ARMOR`)，敌方 HE/火伤害、烟熄火、HE 弹孔、诱饵仍然没有录像数据验证，只验证了 GPU = CPU。
* 容量见上；`ev_*` 张量是每次调用新分配的，调用方不用拷贝。弹道 id 是每局的计数器 (CPU 的 `item_id_fn` 在 Arena 里是装备 id，`GpuSim` 不需要)。
* 死亡时 `nades` 由回合模块清零 (`kill_one`)，本模块也会在 `damage` 里清零，幂等。
* 浮点: `cos/sin` 用 CUDA double 实现，和 libm 可差 1 ulp；对拍里最大轨迹差 5.7e-14 m，所有离散事件 (反弹次数、引爆 tick、格子数、命中) 完全一致。
