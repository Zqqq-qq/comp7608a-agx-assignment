# GPU visibility and observation tensors (gpusim/vis.py, gpusim/obs.py)

## 可见性 (gpusim/vis.py)

`gpusim/vis.py` 是 `fpssim/visibility.py::visible_enemies` 的批量 GPU 移植 (CPU 规则在 docs/visibility.md，对 25 局录像的每对 0.99997-0.999999)。

```python
from gpusim.vis import visible, whitebox_mesh, candidates
mesh  = GpuMesh(TriMesh.tri)            # Dust2: 平台网格;  白盒图: whitebox_mesh(static_map, device)
parts = visible(state, mesh, tick, smoke_fn=None)   # bool [E,10 观察者,10 目标,3 (head,chest,abdomen)]
seen  = parts.any(-1)                                # [E,10,10]
# 接烟: smoke_fn = lambda p0, p1, env, t: grenades.smoke_blocks(p0, p1, env, t)   (GpuSim.visibility() 就是这样)
```

* 规则: 观察者存活且不在致盲窗 (`blind_start <= t < blind_until`)；目标存活敌人；水平角 (到目标脚) <= 55 度；每个身体点 (头 h-0.16，胸
  (上身下沿+h-0.18)/2，腹 0.3h，h = 1.8 站 / 1.1 蹲，上身下沿 0.75 / 0.45) 的仰角和 pitch 之差 <= 45 度、静态世界不挡 (float64 any-hit，
  `GpuMesh.blocked`，与 `TriMesh.intersect` 同一个判据)、烟不挡；眼高 1.62 / 0.95。火不挡视线。
* `tick`: int，或 `[E]` 张量 (每局自己的时钟，也传给 `smoke_fn`)。`state` 需要 x y z yaw pitch (f64), crouch alive (bool), blind_start blind_until (整型)。
* 先用 float64 的锥体预筛 (`candidates`)，只对通过的 (局, 观察者, 目标, 点) 做一次 BVH 线段测试 (一次 `nonzero` 同步)，再对通过的线段问烟。
* 白盒图视线几何: `whitebox_mesh` 用 `tools.meshmove_wb_validate.triangulate` (float32 箱体、台阶坡道、地面 -0.002，与 `BoxContact` 同一份几何) 三角化成世界坐标
  (basis 乘 float32 值，精确)，再建 `GpuMesh`。`GpuSim.load_map` 里白盒网格就是同一份三角形。
* 对 CPU 版的修正: 旧版用 `torch.where(cr, 0.95, 1.62)` 得到 float32 常数 (眼高误差 5e-9 m)，现在是 float64。

### 对拍 (gpusim/test_vis.py, 对象 `fpssim.visibility.visible_enemies`)

录像帧 (frames.npz 的 live 帧，一半选平台 `vis` 位图里确有敌方视线的帧)，每图 900 帧 (molo 只有 300 帧)，CPU 参考用 `TriMesh` (Dust2) / `BoxContact` (白盒)：

| 地图 | 敌方 (观察者,目标) 对 | CPU 可见的对 / 点 | 部位集合相同 | 加烟后可见的对 / 点 | 加烟后不同 | 烟 / 弹孔 | 被烟遮掉的点 | `smoke_blocks` 原始线段 |
|---|---|---|---|---|---|---|---|---|
| Dust2 | 45000 | 707 / 1709 | 45000 | 617 / 1479 | 0 | 1431 / 851 | 230 | 20000 次 (2791 为真) 0 不同 |
| nevaio | 45000 | 961 / 2042 | 45000 | 834 / 1789 | 0 | 1431 / 829 | 253 | 20000 次 (2777) 0 不同 |
| borgo | 45000 | 983 / 1981 | 45000 | 782 / 1596 | 0 | 1431 / 840 | 385 | 20000 次 (2766) 0 不同 |
| molo | 15000 | 463 / 1333 | 15000 | 349 / 996 | 0 | 481 / 277 | 337 | 20000 次 (3030) 0 不同 |

烟 = 随机放在观察者和敌人之间 (随机年龄 0-1090 tick，含已过期和未来创建)，再用真实的子弹弹孔内核加随机弹孔；CPU 侧是每帧一个 `GrenadeSystem`。
另外在 `test_grenades` 的锁步里每 30 tick 比一次完整的 `visible` (真实的烟生命周期、爆炸 / 子弹弹孔、闪光致盲窗、死亡)：
fuzz 每图 73600 次 (观察者, 目标) 对、stack 每图 80000 次、rec 164500 / 94500 / 164500 / 52500 次 (dust2 / nevaio / borgo / molo)，**0 处部位集合不同**。
白盒的三角化视线与 `BoxContact` 在这些检查里完全一致 (包括台阶、箱体边、地面 -0.002)；已知的潜在差别: 三角形网格的地面向界外多铺 20 m，
`BoxContact` 的地面只在界内，视线两端都在界内时无差别。

### 吞吐 (1 张 R6000, `python3 -m gpusim.test_vis --bench`, 玩家位置取自录像随机帧，约 40% 的局有 1-3 个烟)

| 地图 | E | 预筛后的视线线段 | `visible` 无烟 | `visible` 带烟 | 预筛 (仅锥体) | env-决策 / s (带烟) |
|---|---|---|---|---|---|---|
| Dust2 | 4096 | 17.3 万 | 3.0 ms | 3.1 ms | 0.4 ms | 134 万 |
| Dust2 | 16384 | 67.6 万 | 9.3 ms | 9.5 ms | 0.9 ms | 172 万 |
| nevaio | 4096 | 15.6 万 | 2.1 ms | 2.2 ms | 0.4 ms | 187 万 |
| nevaio | 16384 | 63.9 万 | 6.1 ms | 6.3 ms | 0.9 ms | 260 万 |

时间几乎全在 float64 BVH 线段测试 (`GpuMesh.blocked`) 上；烟查询 (每条线段对有效烟做一次点线距离) 只增加 0.1-0.2 ms。每个决策一次，不是每个 tick。

### 已知差距

* 时间戳: `t` 与 `blind_start/blind_until` 需要在同一时钟 (GpuSim 用批时钟 `gtick`)。
* Mirage 没有 `GpuMesh` (范围外)。
* 不是逐帧的"平台真值"对拍: 对平台录像 `vis` 位图的一致率是 CPU 版的 0.99997-0.999999 (docs/visibility.md)，GPU 版与 CPU 版逐点相同，所以继承这个数字。

## 观察输出张量 (gpusim/obs.py)

每个决策边界给每个席位一条定长特征向量：`obs[E,10,OBS_DIM]`，`OBS_DIM = 1047`，float32，**只含该席位的合法观察**
（规则：`fpssim/obs.py`、`docs/obs.md`、平台指南第 5 节）。纯向量化 torch 实现，没有自己的 CUDA kernel；炸弹 / 掉落物的点可见性用
`GpuMesh.blocked`（float64 any-hit）；声音不再依赖网格（平台没有遮挡效果）。文件：`gpusim/obs.py`（构建、解码、声音缓冲），`gpusim/test_obs.py`（对拍 + 合法性 + 吞吐）。

### 接口

```python
from gpusim.obs import ObsStatic, GpuAudio, build_obs, decode_obs, SCHEMA, OBS_DIM, schema_table

st = ObsStatic(static_map_json, device)        # 每张图一次：归一化中心、zone 地标、包点、地图编号
au = GpuAudio(E, device)                       # 声音发射器缓冲（CPU AudioEmitter 里会被听到的那部分），每个 env 容量 96 条

# 每个 60 Hz 物理 tick
prev = au.snapshot(s)                          # 在移动之前
...                                            # 移动 / 武器 / 射击 / 回合 / 道具
au.step(prev, s, events)                       # events 见下，全部可省略

# 每个决策边界（tick % 3 == 0）
vis = gpusim.vis.visible(s, mesh, t, smoke_fn)               # bool [E,10 观察者,10 目标,3 部位(head,chest,abdomen)]
obs = build_obs(s, vis, st, mesh=mesh, audio=au.flush((fire_pos, fire_valid)), smoke_fn=smoke_fn, out=None)   # float32 [E,10,OBS_DIM]
d   = decode_obs(obs, e, seat, st)             # 单局单席位 -> 嵌套 dict，字段名同 fpssim.obs.build_observation
```

* `build_obs(s, vis_parts, st, mesh=None, audio=None, smoke_fn=None, out=None, ctx=None)`：`mesh=None` 时炸弹 / 掉落物只做视锥判断，
  不做 LOS；`audio=None` 时声音槽为空；`smoke_fn(p0,p1,env_idx,tick)` 同 `GpuGrenades.smoke_blocks`（炸弹 / 掉落物点可见性也受烟影响）；
  `out=` 传入预分配 `[E,10,OBS_DIM]` 张量可省一次分配。
* `GpuAudio.step(prev, s, events)` 每个物理 tick 调一次；和平台一致（`Arena.step`），**只有决策 tick 自己的发射器进入观察**：`step` 开头丢弃上一 tick 留下的发射器，
  所以决策边界的 `flush()` 拿到的就是最后一个 tick 的。`events`（都是可选）：`reload [E,10]`（reload_start 的席位）；`bounce [E,8]` + `bounce_pos [E,8,3]`；
  `fire_started [E,8]` + `fire_started_pos [E,8,3]`（本 tick 每个 molotov / incgrenade 的 `detonate` 事件各一个，CPU 的 `detonate`、`fire_started` /
  `fire_failed`、`fire_extinguished` 都各算一个）；`plant_complete / defuse_complete / bomb_explode [E]`；`beep [E]`（0 / 1 / 2 快；缺省按 `fpssim.arena.BEEP_SLOW / BEEP_FAST`
  （距 plant_complete 的偏移）由 `bomb_state / bomb_fuse_end / bomb_planted_tick` 自动产生）。脚步 / 跳 / 落地由 `prev` 与当前状态推出（cs2-web 脚步累加器：
  `step_distance` 增量累加到 1.85 m，速度 2.5-12 m/s，蹲 / walk 清零，一 tick 里跳变 > 2.5 m 清零）。`fire / draw / throw / plant_start / defuse_start` 事件即使传入也被忽略
  （枪声、拔枪、投掷、开始安放 / 拆除永远听不到）。`flush(fires=(pos [E,F,3], valid [E,F]))` 返回发射器表并清空缓冲；传入 `fires`（`GpuGrenades` 的 `fi_pos / fi_valid`）时
  每个燃烧中的火追加一个 `fire_ambient`（半径 24 m，无方向），与 `Arena.step` 一致；`dropped` 统计溢出条数。
* `hear(s, em)`（`build_obs` 内部调用）= `_audible` 的向量化版本，见"声音规则"。
* `decode_obs`：以"剩余 tick"存的时间字段解码成绝对 tick（已过期的值解码成当前 tick）；哨兵字段（`reload_until`, `last_shot`, `ladder_id`, `fuse_end_tick`）解码成 None；
  yaw 由 sin/cos 还原（范围 (-pi, pi]）。

### 需要的 state 键（SPEC 名；可选键括号内为缺省）

* 玩家 `[E,10]`：`x y z vx vy vz yaw pitch`(f64) `alive crouch grounded helmet kit has_bomb`(bool) `hp armor`(f64) `cash step_distance`
  `movement_mode`(0 地面 1 空中 2 梯子 3 ladder_exit) `ladder_id`(-1 无) `blind_until throw_ready pickup_ready_tick switch_until`
  `objective`(0/1 安放/2 拆除) `obj_progress`；`[walk_held | act_walk]` `[stand_blocked | mv_stand_blocked]` `[reattach_until | mv_reattach_until]`
  `[nades [E,10,6] i32，tables.UTIL_IDS 顺序]`。
* 武器 `[E,10,3]`：`w_wid w_ammo w_reserve w_shots w_shot_ready w_reload_until w_reload_commit w_last_shot`（-1 无）`w_reload_committed w_reload_shell w_pressed w_inacc w_rs[...,7]`；
  玩家级 `active zoom`。
* 比赛 `[E]`：`tick [t0] round_index round_start_tick live_end post_end phase attack_team round_wins[E,2] loss_level[E,2]`，
  `bomb_state bomb_carrier bomb_pos[E,3] bomb_fuse_end bomb_duration [bomb_site] [bomb_planted_tick（GpuAudio 的自动 beep 用）]`，
  `[overtime_number] [win_target]`（缺省 0 / 13）。
* 掉落物 `[E,K]`：`wi_valid wi_kind(WEAPON_IDS 下标) wi_pos[E,K,3]`（缺省视为无）。键名与 `gpusim/rounds.py` 的 registry 一致。

### 合法性

张量里不会出现：敌人的 hp / 现金 / 弹药 / 库存 / 武器时钟、不可见敌人的任何信息、隐藏的炸弹位置 / 携带者 / 包点、非本人的 plant / defuse 进度、
声源的精确坐标与身份。可见敌人只取 `vis_parts` 里 any(parts) 且双方存活的目标，所有敌人槽位的特征都乘以 valid；
测试用"扰动隐藏状态"验证（见下）。声音只有 `type / direction / distance_band`。

### 归一化约定

位置 `(p - 地图 bounds 中心)/100 m`；速度 /10；相对偏移（视角系：前 / 右 / 上）/50，距离 /100；现金 /16000；hp、armor /100；时间字段 = 距当前 tick 的剩余 tick，
计时器 /60（秒），blind /300，fuse /2400，plant / defuse 进度 /600，round_tick 与阶段剩余 /7560，match_tick /2e5，round_index /24；
朝向用 (sin, cos)，pitch /(pi/2)；后坐 / view punch ×10 rad，inaccuracy ×20 rad，punch_index /64，shots /30，距上次开枪 min(ticks,6000)/600。
类别量全部 one-hot（武器 id 24 维，声音 kind 13 维 ...）。空槽全 0 并带 valid 标志。回放数据上各字段 max|值| 都 <= 2.7（见测试输出 `fields with max|value| > 2`）。

### Schema（`SCHEMA` = [(name, start, length, description)]；重复组只列第一个条目）

分组大小：round 29，me 43，me.w0..w2 各 45（共 135），visible 敌人 5×48，teammates 4×44，bomb 37，world_items 6×32+1，sounds 8×27+1。
`en{k}.*`（k=0..4，每条 48 维）、`tm{k}.*`（k=0..3，44 维）、`wi{k}.*`（k=0..5，32 维）、`snd{k}.*`（k=0..7，24 维）、`me.w{k}.*`（k=0..2，45 维）按此顺序依次排列，
起点见 `SCHEMA` / `OFF[name]`。

| range | name | len | description |
|---|---|---|---|
| 0-4 | rd.map | 5 | one-hot map id (dust2, mirage, borgo, molo, nevaio) |
| 5-5 | rd.match_tick | 1 | match_tick / 2e5 |
| 6-6 | rd.round_index | 1 | round_index / 24 |
| 7-7 | rd.round_tick | 1 | ticks since round start / 7560 |
| 8-11 | rd.phase | 4 | one-hot buy, live, post, finished |
| 12-12 | rd.phase_remaining | 1 | phase_remaining_ticks / 7560 |
| 13-13 | rd.team | 1 | own team (0/1) |
| 14-18 | rd.seat | 5 | one-hot own seat index inside the team |
| 19-19 | rd.side_attack | 1 | 1 if own team attacks (side == attack) |
| 20-21 | rd.round_wins | 2 | (own, enemy) round wins / 13 |
| 22-23 | rd.alive | 2 | (own, enemy) alive count / 5 |
| 24-24 | rd.loss_level | 1 | own loss_level / 5 |
| 25-25 | rd.overtime | 1 | 1 if period != regulation |
| 26-26 | rd.overtime_number | 1 | overtime_number / 10 |
| 27-27 | rd.win_target | 1 | win_target / 13 |
| 28-28 | rd.buy_remaining | 1 | (buy_deadline_tick - match_tick) / 1860 (negative once the deadline has passed) |
| 29-31 | me.pos | 3 | (x,y,z) - map centre, / 100 m |
| 32-33 | me.yaw | 2 | (sin, cos) of yaw |
| 34-34 | me.pitch | 1 | pitch / (pi/2) |
| 35-37 | me.vel | 3 | (vx,vy,vz) / 10 m/s |
| 38-39 | me.vel_view | 2 | (forward, right) horizontal velocity in the view frame / 10 |
| 40-40 | me.hp | 1 | hp / 100 |
| 41-41 | me.armor | 1 | armor / 100 |
| 42-42 | me.helmet | 1 | helmet flag |
| 43-43 | me.has_kit | 1 | defuse kit flag |
| 44-44 | me.cash | 1 | cash / 16000 |
| 45-45 | me.alive | 1 | alive |
| 46-46 | me.crouch | 1 | crouch |
| 47-47 | me.grounded | 1 | grounded |
| 48-48 | me.walk | 1 | walk held (= me.walk = me.quiet) |
| 49-49 | me.stand_blocked | 1 | stand_blocked |
| 50-52 | me.active | 3 | one-hot active_slot |
| 53-55 | me.zoom | 3 | one-hot zoom_level (0,1,2); ads_progress = zoom>0 |
| 56-59 | me.movement_mode | 4 | one-hot ground, air, ladder, ladder_exit |
| 60-60 | me.ladder_id | 1 | (ladder_id + 1) / 64 (0 = none) |
| 61-61 | me.reattach_rem | 1 | ticks until reattach_until / 60 |
| 62-62 | me.pickup_rem | 1 | ticks until pickup_ready_tick / 60 |
| 63-63 | me.switch_rem | 1 | ticks until switch_until / 60 |
| 64-64 | me.throw_rem | 1 | ticks until throw_ready / 60 |
| 65-65 | me.blind_rem | 1 | blind_ticks / 300 |
| 66-71 | me.throwables | 6 | count of (hegrenade, flashbang, smokegrenade, molotov, incgrenade, decoy) / 2 |
| 72-72 | me.carrying_bomb | 1 | carrying_bomb |
| 73-73 | me.w0.present | 1 | slot holds a weapon |
| 74-97 | me.w0.id | 24 | one-hot weapon id (tables.WEAPON_IDS) |
| 98-98 | me.w0.ammo | 1 | ammo / 100 |
| 99-99 | me.w0.reserve | 1 | reserve / 200 |
| 100-100 | me.w0.shot_ready | 1 | ticks until shot_ready / 60 |
| 101-101 | me.w0.reloading | 1 | reload_until is set |
| 102-102 | me.w0.reload_rem | 1 | ticks until reload_until / 60 |
| 103-103 | me.w0.commit_rem | 1 | ticks until reload_state.commit / 60 |
| 104-104 | me.w0.committed | 1 | reload_state.committed |
| 105-105 | me.w0.shell | 1 | reload_state.shell |
| 106-106 | me.w0.shots | 1 | shots / 30 |
| 107-107 | me.w0.has_last_shot | 1 | last_shot is set |
| 108-108 | me.w0.since_shot | 1 | min(ticks since last_shot, 6000) / 600 |
| 109-109 | me.w0.punch_index | 1 | aim_punch.index / 64 |
| 110-111 | me.w0.punch | 2 | (pitch, yaw) aim punch * 10 rad (= recoil_pitch/yaw) |
| 112-113 | me.w0.punch_vel | 2 | (velPitch, velYaw) rad/s |
| 114-115 | me.w0.view_punch | 2 | (viewPitch, viewYaw) * 10 rad |
| 116-116 | me.w0.inaccuracy | 1 | inaccuracy * 20 rad |
| 117-117 | me.w0.pressed | 1 | trigger_state.pressed |
| 208-208 | en0.valid | 1 | slot holds a visible enemy (slots sorted by distance, nearest first) |
| 209-213 | en0.seat | 5 | one-hot enemy seat index inside the enemy team |
| 214-216 | en0.pos | 3 | enemy (x,y,z) - map centre, / 100 |
| 217-219 | en0.rel | 3 | (forward, right, up) offset from own feet in own view frame / 50 |
| 220-220 | en0.dist | 1 | distance / 100 |
| 221-222 | en0.yaw | 2 | (sin, cos) enemy yaw |
| 223-223 | en0.pitch | 1 | enemy pitch / (pi/2) |
| 224-224 | en0.crouch | 1 | enemy crouch |
| 225-248 | en0.weapon | 24 | one-hot appearance weapon id (active weapon) |
| 249-252 | en0.movement_mode | 4 | one-hot enemy movement_mode |
| 253-255 | en0.parts | 3 | visible parts (head, chest, abdomen) |
| 448-452 | tm0.seat | 5 | one-hot teammate seat index inside the team |
| 453-453 | tm0.alive | 1 | alive |
| 454-454 | tm0.cash | 1 | cash / 16000 |
| 455-458 | tm0.zone | 4 | one-hot nearest route landmark (ObsStatic.zone_names; zeros for none) |
| 459-482 | tm0.weapons | 24 | multi-hot weapon ids carried (equipment, knife excluded; zeros when dead) |
| 483-488 | tm0.throwables | 6 | throwable counts / 2 (zeros when dead) |
| 489-489 | tm0.armor | 1 | armor > 0 (equipment) |
| 490-490 | tm0.helmet | 1 | helmet (equipment) |
| 491-491 | tm0.kit | 1 | defusekit (equipment) |
| 624-629 | bomb.state | 6 | one-hot shown state: held, world, planted, defused, exploded, unknown |
| 630-630 | bomb.known | 1 | id/carrier/position/site are given (own team attacks, or bomb / carrier visible) |
| 631-631 | bomb.fuse_valid | 1 | fuse_end_tick is not null |
| 632-632 | bomb.fuse_rem | 1 | (fuse_end_tick - match_tick) / 2400 |
| 633-642 | bomb.carrier | 10 | one-hot carrier seat (known and carried) |
| 643-643 | bomb.carrier_me | 1 | carrier is the observer |
| 644-644 | bomb.has_pos | 1 | position given |
| 645-647 | bomb.pos | 3 | bomb position - map centre, / 100 |
| 648-650 | bomb.rel | 3 | bomb offset in own view frame / 50 |
| 651-651 | bomb.dist | 1 | distance to bomb / 100 |
| 652-655 | bomb.site | 4 | one-hot site (ObsStatic.site_names), zeros when null |
| 656-656 | bomb.is_planter | 1 | observer is planting (plant_progress given) |
| 657-657 | bomb.plant_progress | 1 | plant progress ticks / 600 |
| 658-658 | bomb.is_defuser | 1 | observer is defusing (defuse_progress/duration given) |
| 659-659 | bomb.defuse_progress | 1 | ticks / 600 |
| 660-660 | bomb.defuse_duration | 1 | ticks / 600 |
| 661-661 | wi0.valid | 1 | slot holds a visible world item (nearest first) |
| 662-685 | wi0.kind | 24 | one-hot weapon id of the item |
| 686-688 | wi0.pos | 3 | item (x,y,z) - map centre, / 100 |
| 689-691 | wi0.rel | 3 | offset in own view frame / 50 |
| 692-692 | wi0.dist | 1 | distance / 100 |
| 853-853 | wi.count | 1 | number of visible world items / 8 (slots hold the nearest 6) |
| 854-854 | snd0.valid | 1 | slot holds a heard sound (emission order) |
| 855-867 | snd0.kind | 13 | one-hot sound type (SOUND_KINDS) |
| 868-872 | snd0.dir | 5 | one-hot direction: self, unknown, left, right, center |
| 873-877 | snd0.band | 5 | one-hot distance_band: self, unknown, near, mid, far |
| 1046-1046 | snd.count | 1 | number of heard sounds / 8 (slots hold the first 8) |

### 与 CPU 观察的对应关系 / 假设

* 敌人：槽位按距离（脚到脚 3D）从近到远排序（并列按座位序），CPU 按座位序；5 个槽位正好容纳 5 个敌人。字段同 `_enemy_entry`
  （seat/team/x/y/z/yaw/pitch/crouch/weapon/movement_mode/parts；`lean` / `climb_velocity` 在 CPU 里恒为 0，不放进张量）。
* 队友：zone = 最近的 `route_landmarks`（没有就用 sites），最多 4 个；equipment = 武器 id 多热（不含刀）+ 投掷物计数 + armor / helmet / defusekit 标志，死亡时全 0（CPU 同样）。
  这两项在 CPU 里本身就是猜测（docs/obs.md 的 "Uncertain" 2）。
* 炸弹：`bomb_view` 的逐字实现：进攻方永远 known；防守方 held 时看携带者是否被自己看见，world / planted / defused / exploded 时看炸弹点是否可见
  （55/45 度视锥 + 退后 3 cm 的 LOS + 烟）；隐藏时 state 只剩 planted / defused / exploded / unknown，fuse 随 state 给出。
  **plant / defuse 进度**：CPU Arena 没有填 `planter / plant_progress / defuser / ...`（`view_from_arena` 取不到），GPU 版按合同在 `objective` 激活期间给自己：
  `plant_progress = obj_progress`（ticks），`defuse_progress = obj_progress`，`defuse_duration = bomb_duration`。
* 掉落物：可见的武器（视锥 + LOS），最近的 6 个，另有总数特征；`kind` = 武器 id，条目 `id` 字符串不进张量。
* **声音规则**（`fpssim/obs.py` `_audible` / `sounds_for`，在我们自己的 training.jsonl 上拟合，docs/obs.md "Sounds: listener rules fit on our own training.jsonl"）：
  只含决策 tick 的发射器；别人的声音只有 footstep（远端副本，r 25）、land_hard（r 30）、land_soft（r 25）、jump（r 16）、grenade_bounce、bomb_beep / beep_fast、
  bomb_planted / defused / exploded、fire_started、fire_ambient（r 24）；自己的只有 footstep（本地副本）、land_hard / soft、reload，一律 self / self；
  枪声（自己的和别人的）、拔枪、grenade_thrown、开始安放 / 拆除永远听不到，所以这些不进发射器表，`SOUND_KINDS` 只有 13 种。
  无位置的 -> unknown / unknown；半径外听不到；**没有遮挡**；距离从听者的**脚**到声源（near < 8 m，mid < 20 m，其余 far）；
  方向左右**镜像**（声源在右边 -> `left`），`|sin(相对方位角)| < 0.2` 为 center，非定向种类为 unknown；同一个物理声音的多个副本**不合并**
  （一次落地给 2-3 条）；死人什么都听不到。8 个槽按发射顺序，超出的只计入 `snd.count`。
* `buy_deadline_tick`：张量里存 `(round_start_tick + 1860 - tick)/1860`。CPU 观察对任意回合都写常数 1860（`view_from_arena` 的默认值，Arena 没有这个属性），
  所以 round 0 之外与 CPU 数值不同；测试里 GPU 值与 `round_start_tick + 1860` 比较。
* CPU `me` 里恒为占位的字段（stamina=100, lean_offset=0, sprinting=False, recoil=0, reload=0, climb_velocity=0, exit_target=None, weapon_status=None）
  以及 item 句柄 `slots`、`receipts`、`messages`、首拍的 `map` 不在张量里；`duck` 与 `quiet` 用 `crouch` 状态和 `walk` 持键代替。
  `me.reload` 的有用信息在每槽的 `reload_rem`。
* 位置 / 时间用 float32 存储，解码后 float64 误差 < 1e-4 m（位置）、< 2e-6 rad（角度）。

### 测试（`python3 -m gpusim.test_obs`，单张 GPU）

命令：`CUDA_VISIBLE_DEVICES=1 python3 -m gpusim.test_obs --maps nevaio-r3-v54,borgo-r3-v54,molo-r3-v54,dust2-cs2-v54 --arenas 4 --steps 330 --snap 5`
（约 150 s；每张图 4 个 Arena，模式 random / plant（拆除完成）/ explode（把炸弹时钟拨到 1790 tick 之后走快速 beep，再强制引爆）/ wipe（团灭 -> post -> 下一回合））。
需要 CPU 侧新的 `fpssim/obs.py`、`fpssim/arena.py`（新声音规则）：服务器共享目录 `sim/` 里还是旧版，所以测试在一个私有目录
`./fps_data/tmp/obs_fork_sim`（指向 `sim/` 的符号链接 + 这两个文件的新副本）里运行，没有改共享目录里的 CPU 文件。

场景：脚本化（全知）随机 bot 驱动真正的 CPU `Arena`：买装备（现金随机 1500-9000，护甲 / 头盔 / 四类投掷物 / 狙 / 拆弹器 ...），live 开始时传送进接触距离，
随机移动（跑 / walk / 蹲，每 6 步一换）/ 开枪 / 跳 / 开镜 / 换枪 / 装填 / 投掷（偏重燃烧瓶，产生 fire_started / fire_ambient），定点击杀（掉落物、炸弹落地），
一个 plant + defuse 场景和一个强制引爆场景。每 5 个决策步取一次快照，另外只要有稀有声音（跳 / 落地 / 装填 / 手雷弹跳 / fire_started / 炸弹事件）就额外取一次；
每个物理 tick 把同一个 Arena 的事件和状态喂给 `GpuAudio`，每个决策步对比一次发射器表。

| 地图 | 快照 x 10 席 | 字段比较数 | 不一致 | `gpusim.vis` 与 CPU parts 不同的三元组 |
|---|---|---|---|---|
| nevaio（whitebox） | 338 | 437 112 | **0** | 0 / 101 400（135 个快照有烟） |
| borgo（whitebox） | 333 | 426 257 | **0** | 0 / 99 900（164 个有烟） |
| molo（whitebox） | 335 | 437 451 | **0** | 0 / 100 500（86 个有烟） |
| dust2（精确网格） | 367 | 456 342 | **0** | 0 / 110 100（114 个有烟） |

* **观察用的 `vis_parts` 现在是 `gpusim.vis.visible` 的输出**（白盒用 `gpusim.vis.whitebox_mesh`；烟用 CPU 每个快照的烟列表做 `smoke_fn`），与 CPU `visible_enemies` 的结果逐个三元组相同（4 张图共 0 / 412 000）。
* 比较内容：解码后的 GPU 观察与 `fpssim.obs.build_observation` 逐字段对比（me 全部合法字段、3 个武器槽的全部字段、队友、可见敌人含 parts / 武器 / 移动模式、声音（排序后的
  (type, direction, distance_band)，不合并）、炸弹（state / fuse / id / carrier / position / site / 进度）、掉落物（最近 6 个 + 总数）、回合 / 阶段信息）。
  位置 < 1e-4 m、角度 < 2e-6 rad、速度 < 1e-5、其余整数 / 布尔 / 字符串完全相等。
* **发射器对拍**：每个决策步（5 280 / 5 280 个 Arena 步）GPU 发射器表（kind / 来源 / 位置 / local-remote 标志，不合并）与 CPU `audio_events`（限于能被听到的 kind）完全一致。
  所有步里的发射器数：footstep 136、land_hard 75、land_soft 16、jump 4、reload 3、grenade_bounce 115、bomb_planted 8、bomb_beep 20、bomb_beep_fast 8、bomb_defused 2、
  bomb_exploded 4、fire_started 10、fire_ambient 2 916。
* **听到的声音**（快照里 CPU 的 `sounds`，四张图合计）覆盖了全部 13 种，direction / band 的 self/self、unknown/unknown、left / right / center x near / mid / far、unknown x near / mid / far 都出现过。
* 覆盖：所有阶段（buy / live / post）、炸弹状态 held / world / planted / defused / exploded / 隐藏的 unknown、死亡席位、被闪致盲、装填中、plant / defuse 进度、掉落物、烟、燃烧瓶火。
* **合法性（扰动）测试**：同一批状态下 (a) 随机改写一个队伍的全部隐藏状态（hp / armor / helmet / kit / cash / 投掷物 / 全部武器槽的弹药 / 时钟 / 后坐 / 非激活槽武器 id /
  blind / throw_ready / switch / pickup / step_distance；没有被任何观察者看到的玩家还改位置 / 朝向 / 速度 / 姿态 / 持枪），`vis_parts` 不变，对方队伍每个席位的张量 **逐位相同**
  （每图 2 x 1 690 / 1 665 / 1 675 / 1 835 行）；(b) 删掉所有没有任何观察者看到的掉落物 -> 全体张量逐位相同；(c) 把没有任何防守方知道的炸弹移到别处（位置 / 包点）-> 防守方张量逐位相同
  （800-1 700 行）；(d) 把隐藏的携带者换成另一个没被看到的进攻方 -> 防守方张量逐位相同（800-1 015 行）。四张图全部通过。
* 数值范围：各字段 |值| 最大 2.6（whitebox molo 地图很大，相对偏移 /50 可达 2.4；`me.w1.reload_rem` 2.25 s，`inaccuracy` 2.6 等），没有 NaN。
* **吞吐**（共享的 R6000 GPU 1，别的任务同时在用）：E=4096：**9.5 ms**/次（不含声音和网格查询 6.4 ms）；E=16384：**26.0 ms**/次（14.0 ms）。
  输出张量 164 / 654 MB，峰值额外显存约 0.64 / 2.55 GB（炸弹 / 掉落物点可见性走 `GpuMesh.blocked`，只对视锥内候选做查询；声音现在没有网格查询）。
  一个决策步每个 env 的开销 1.6 us（E=16384，含声音）。

### 已知差距

* **未覆盖 / 未验证**：梯子（`movement_mode` 2/3、`ladder_id`）在测试用的 5 张图里没有梯子，只验证了 ground / air；加时（`period`, `overtime_number`, `win_target` 非默认值）
  只验证了缺省路径；Mirage 没有网格，`mesh=None` 时炸弹 / 掉落物只做视锥判断，未测试。
* **声音**：规则全部来自 CPU 的 `AudioEmitter` / `_audible`（docs/obs.md 里 137 526 / 137 526 个决策步与平台真值一致，对的是平台的发射器输入；我们自己的发射器侧——脚步 F1 0.67-0.76、
  落地 / 跳跃阈值——仍是拟合值）。每个 env 的发射器缓冲 96 条，每个席位 8 个声音槽，溢出丢弃（`GpuAudio.dropped` 计数、`snd.count` 保留总数）。
  `fire_started` 的数量规则（每个 molotov / inc 的 detonate 事件各一个）复制自 `Arena.step` 的当前写法，若以后改成每次点燃一个，集成方传入的 `fire_started` 掩码要相应改；
  `fire_ambient` 需要集成方每个决策步传入燃烧中的火（`GpuGrenades` 的 `fi_pos / fi_valid`），不传就没有。CPU 的 `AudioEmitter` / `Arena.step` 再改规则，需要同步 `GpuAudio`
  （脚步、beep、听觉规则这几天已经改过三次）。快速 beep 靠把炸弹时钟拨到 1790 tick 之后才测到（正常回合 330 步里到不了）。
* **敌人排序**与 CPU 不同（按距离而不是座位），掉落物只保留最近 6 个；两者都有计数 / 完整性在 `wi.count`。
* **`me.reload`/`recoil`/`stamina` 等占位字段**没有进张量（见上），若以后平台给出真实含义需要补；`receipts`（购买 / 丢弃回执，`gpusim.rounds` 的 `rcpt` 张量里有）、`messages` 也还没有进入张量。
* **时间字段只给"剩余 tick"**：已经过期的计时器全部为 0，不保留"过期多久"；`last_shot` 距今超过 6000 tick 截断。
* **CPU Arena 与合同不一致、测试里做了对齐的地方**：`plant_progress / defuse_*`（Arena 不填）、`vis` 位图（Arena 不提供，持有炸弹的携带者规则要用）、`buy_deadline_tick`（CPU 恒为 1860）、
  whitebox 上 obs 用 `MapGeom.los`（地面 z=0）而可见性用 `BoxContact`（地面 z=-0.002）两套几何，测试里把 obs 的 LOS 换成 BoxContact；GPU 版统一用与 `BoxContact` 等价的三角化盒子网格。
* 张量较大（每席位 1047 维，E=16384 时 654 MB，`build_obs` 峰值额外显存约 2.5 GB）；如需缩小可调 `NITEM / NSND / NEN` 常量（`SCHEMA` 自动跟随），
  或只对要决策的席位调用（目前总是 10 席全算）。
