# GPU player movement and player-vs-player collision (`gpusim/move.py`, `gpusim/collide.py`)

Batched CUDA port of the two CPU modules the simulator needs every tick:

* `GpuMover.step` = `fpssim.meshmove.MeshMover.step` (cs2-web `stepPlayer` on the triangle mesh, with the platform deviations of
  `docs/movement_mesh.md`), for all alive players of E matches at once.
* `resolve_players` = `fpssim.arena.Arena._resolve_players` (cs2-web `resolveAllPlayerCollisions`, two pair passes), one thread per match.

One algorithm for all maps: Dust2 (the real mesh, `collision[0]`), the three whitebox maps (triangulated exactly like
`tools/meshmove_wb_validate.py`, see `docs/movement_mesh_whitebox.md`) and, with the same code, Mirage (informational result below).
The old axis-sweep `Mover`/`BoxWorld` model is **not** ported. Everything is float64 and built with `-fmad=false`, so each expression
rounds like numpy/CPython; the rounding of `math.hypot` is reproduced exactly and `math.sin/cos` to within 1 ulp (see "Exactness").

Files: `gpusim/move.py` (host, `GpuMover`), `gpusim/move_kernels.cu` (all kernels, JIT-built with `torch.utils.cpp_extension.load_inline`
into `$TORCH_EXTENSIONS_DIR`, extension name `fpsmove`), `gpusim/collide.py` (`resolve_players`), tests `gpusim/test_move.py`,
`gpusim/test_collide.py`.

## Interface

```python
from gpusim.move import GpuMover
mv = GpuMover(map_static, assets_dir, 'cuda:0')   # one per map; map_static = static_<map>-v54.json['map'];
                                                  # assets_dir = ref/assets (Dust2/Mirage meshes; whitebox maps need no file)
st = mv.new_state((E, 10))                        # or build the dict yourself (keys below), contiguous tensors
act = mv.prep_action(held_action, (E, 10))        # once per decision step (optional), reused for its 3 ticks
mv.step(st, act, maxspeed, locked, tick, freeze=None)   # one 60 Hz tick, in place, alive players only
mv.resolve_players(st, locked)                    # = gpusim.collide.resolve_players(st, locked, mv); right after step()
mv.errors(), mv.reset_errors()                    # sticky bit mask: 1 candidate list overflow (kmax), 2 > 64 broad-phase cells,
                                                  # 4 > 96 contacts in one hull query.  0 in every test.
```

`GpuMover(..., world=<MeshWorld>, whitebox=<bool>, kmax=4096)` accepts an already built CPU `MeshWorld` (the tests do). The world
builder imports `fpssim`, and for whitebox maps `tools.meshmove_wb_validate` (so the repo root must be on `sys.path`); building takes
a second or two (the BVH leaf order is cached in `meshcache/`). `kmax` is the capacity of one player's candidate-triangle list;
the buffer is `kmax * E * 10 * 4` bytes (2.7 GB at E = 16384; `kmax=2048` halves it, the largest list seen on Dust2 has 1244 triangles).

State, same shape for all tensors (e.g. `[E,10]`), platform world coordinates (z up). Names are SPEC.md's; the module-private extras
have the prefix `mv_` and are created on first use by `ensure_state()` if the dict lacks them.

| key | dtype | meaning |
|---|---|---|
| x y z vx vy vz yaw pitch | f64 | position (feet), velocity, view angles (yaw wrapped to [-pi, pi)) |
| height | f64 | 1.8 / 1.1, written by `step` (derived from `crouch`) |
| step_distance | f64 | accumulated horizontal distance (`PlayerState.step_distance`) |
| alive crouch grounded last_jump | bool | `alive == False`: the player is not touched |
| movement_mode | i8 | 0 ground, 1 air, 2 ladder |
| ladder_id | i16 | -1, or the index into `map_static['ladders']` |
| mv_jump_buffer | f64 | cs2-web jump buffer (s) |
| mv_reattach_until | i32 | absolute tick before which a ladder attach is refused (tick + 12 after leaving a ladder) |
| mv_stand_blocked | bool | the last stand-up request was refused by a ceiling |

`action`: dict of tensors broadcastable to the state shape, a missing key means 0/False: `move_forward move_right yaw_rate pitch_rate climb`
(float), `jump crouch walk` (bool), `ladder` (0 none, 1 attach, 2 detach). `maxspeed`: weapon max speed M in m/s (tensor or float).
`locked`: objective lock (planting/defusing): velocity zero, crouch forced. `tick`: int, or an int tensor `[E]` (per match) or shaped like
the state; only used for the 12-tick ladder re-attach lock. `freeze` (optional bool tensor) reproduces what `Arena._tick_inner` does
to every player in the buy phase: vx = vy = 0, forward/right = 0, no jump (yaw/pitch input still applies).

Order inside a tick, as in `Arena._tick_inner`: `mv.step(...)` (the CPU calls `mover.step(..., others=(), ...)`, so the old
`pinned`/`_separate` rule is not in play), then `mv.resolve_players(...)`, then weapons.

### collide

`resolve_players(state, locked, world, wall_check=None, swept=False)`; state `[E,N]`, N <= 16: x y z vx vy vz yaw crouch grounded alive;
writes x y z vx vy vz grounded. Same operations in the same order as the CPU: two passes over all pairs i<j of alive players in seat
order; a pair closer than 0.70 m horizontally is handled as follows. If one stands on the other's head (feet within 0.22 m under the
other's top and vz <= 0.1) it is lifted onto the head (grounded, vz clamped to >= 0) and the pair is done. Pairs with <= 0.05 m vertical
overlap and pairs of two locked players are skipped. Otherwise both are pushed apart radially to 0.70 m (everything onto the unlocked one
if the other is locked; direction `(cos yaw, -sin yaw)` of the first player if the centres coincide) and the approach speed along the
normal is cancelled by the push shares.

*Wall check.* The CPU reverts the push of a player whose hull `[x+-0.3, y+-0.3, z+0.46 .. z+height]` would then overlap world
geometry (`world.blockers`). In the CPU Arena that exists on the whitebox maps (`BoxWorld`) and **not on Dust2**: `MeshWorld` has no
`blockers`, so there every push is applied. `wall_check=None` keeps exactly that (`mv.wall_check_default`: True on whitebox maps,
False on Dust2/Mirage); `True`/`False` forces it. On the GPU the check is the mover's SAT between the hull box (shrunk by
`BoxWorld.EPS = 1e-6` on every side) and the collision triangles. A triangle surface has no inside, so a push that carries the hull
through a wall face to the far side of a solid box (possible when a locked partner leaves the other player the whole overlap, up to
0.7 m, which is more than the hull is wide) would not be seen by testing only the new position, and the mover cannot get a player out
of a solid. `swept=True` therefore also tests the hulls 1/3 and 2/3 of the way for pushes longer than 0.3 m (it also blocks some long pushes
that clip a box corner on the way and that `BoxWorld` lets through: 0.2 to 0.35 % more crowded scenes differ from the CPU). The default
`swept=False` is the plain final-box test, i.e. what the CPU does.

## Design

* **Coordinates.** Physics runs in cs2-web raw coordinates (y up) exactly as `MeshMover`; world <-> raw is the fixed signed-permutation
  basis of `static_map['collision'][0]` (applied on entry and exit of a tick, exact for the 0/+-1 matrices).
* **Triangle order.** The CPU `MeshWorld` already stores the triangles in the three-mesh-bvh leaf order (`build_bvh_order`, leaf 16),
  so "visit candidates in ascending id" is the shapecast order and no BVH is traversed on the GPU. `gather_kernel` (thread per
  player) builds the tick's candidate list from the same 2 m x/z grid and the same AABB filter as `MeshWorld.gather` (k-way merge of the
  ascending per-cell lists, dedup) into row `i` of a `[P, kmax]` int32 buffer. `hullIntersect` then walks the list in order, pushing the
  box after each contact, with the support contacts of the skipped triangles (BVH-leaf visibility test) exactly as
  `Local.hull_intersect`. `sweepDown`, step-up, `collide` (3 passes), stance change and the 3 x 1/180 s substep loop are line-by-line
  ports. Per triangle: a 672-byte float64 record (13 SAT axes, their projections, flags) and 48 bytes of float32 (AABB, plane).
* **float32 filters.** The FP64 pipe of these GPUs runs at 1/64 of the FP32 rate. Every candidate is first tested in float32:
  the AABB (triangle bounds are float32 values already; the box is rounded outward and widened by 1e-7 m, far above the 1e-13 m rounding
  of the FP64 SAT it guards) and the triangle's own plane (rejects when the box is more than 1 mm away from it; the float32 error is
  < 1e-4 m). Only candidates that pass go to the exact FP64 SAT. The filters only reject what the FP64 test would reject, so results do not change.
* **Warp-cooperative SAT.** In `step_kernel` one warp handles 32 players and stays converged. All lanes scan their candidate lists in
  batches of 8 (one vote per quiet batch); whenever lanes need a triangle-vs-box SAT or a `sweepDown` candidate test, the warp serves
  the requests two at a time, 13 lanes (one SAT axis each, the same expressions as the scalar code) per request, and replays the
  1e-7 tie rule over the 13 axes (order-preserving int64 keys instead of FP64 compares). A lane that needs a SAT thereby uses 13 lanes
  instead of 1, which was worth 3x on Dust2 (the FP64 pipe of the GPU issues one instruction per 16 cycles whatever the active lanes).
  Scalar per-player code is predicated by a `run` flag; the cooperative calls are made by every lane under warp-uniform conditions.
* **Exactness.** `math.hypot` is a port of CPython 3.12's (bit-exact on 300 000 random inputs); `math.sin/cos` are evaluated in
  double-double (head of the Taylor series) and rounded, which differs from glibc by 1 ulp for 0.27 % of angles (glibc is not correctly
  rounded); the SAT, contacts and everything else use identical expressions. Order-dependent steps (contact order, tie rules, 1e-5 windows
  of `sweepDown`) are kept as in the reference.
* **Collide kernel.** One thread per match; players of a match loaded into registers/local memory, pair loop as in Python, and the wall check
  gathers the triangles around the pushed hull (`blocked_at`, float32 pre-filter + exact SAT).

## Integration notes

* Buy phase: pass `freeze=` (bool `[E,10]`) instead of editing velocities/actions yourself; `locked` = `objective != 0` for planters/defusers.
* `maxspeed` is `Arena._max_speed`: the active weapon's max speed (scoped speed when zoomed), knife 6.0.
* Ladders: the action contract's attach/detach requests go into `action['ladder']` (1 / 2); `ladder_id` is the index into `map_static['ladders']`.
* The mover never changes `alive`, hp or weapons; a dead player must be flagged `alive = False` before the next call.
* `GpuMover.candidates(x, y, z, vx, vy, vz)` returns the candidate-list length of each player (debugging `kmax`).

## Validation

Everything below was run on one idle R6000 (RTX PRO 6000 Blackwell, 96 GB, CUDA 13.0, torch 2.10), logs in
`./fps_data/tmp/gpu_move/final4_{move,collide}.log` (+ `.json`). Reproduce on a node with a free GPU (from the repository root, with
`TORCH_EXTENSIONS_DIR=./fps_data/tmp/torch_ext`):

```
python -m gpusim.test_move    --maps dust2,borgo,molo,nevaio --players 2000 --ticks 150 --procs 48 --bench
python -m gpusim.test_collide --maps dust2,borgo,molo,nevaio --scenes 20000 --rolls 1500 --ticks 90 --procs 48 --bench
```

### Movement (`gpusim/test_move.py`)

CPU rollouts of single players with `MeshMover.step(..., others=())`: 2000 players x 150 ticks per map = 300 000 ticks, starting from nav
nodes (walking with random held 20 Hz actions), sprinting into walls and sliding along them (random strafe), perturbed starts
(airborne with random velocity, crouched), ladders (attach/climb/detach on the maps that have them), objective-locked and buy-phase-frozen
ticks, dead players. Every tick's (pre-state, action) is (1) stepped once on the GPU from the CPU pre-state and compared with the CPU
post-state (teacher forcing, 300 000 ticks per map), and (2) the GPU is run freely from the initial state with the recorded actions
and compared with the CPU state at every tick (free run: errors can accumulate). "exact" = all 11 float fields bitwise equal and all
discrete fields (grounded, crouch, last_jump, stand_blocked, movement_mode, ladder_id, reattach tick) equal.

| map | triangles | single tick exact | position error (max over all ticks) | velocity error max | discrete mismatches | 150-tick free run bitwise | free run: rollouts with max pos error <= 1e-9 m |
|---|---|---|---|---|---|---|---|
| dust2 | 239 733 | 99.935 % | 0 m | 4.4e-16 m/s | 0 | 90.95 % | 100 % (max 0 m) |
| borgo | 1 574 | 99.949 % | 0 m | 2.2e-16 | 0 | 92.55 % | 100 % (max 0 m) |
| molo | 1 274 | 99.936 % | 0 m | 4.4e-16 | 0 | 91.6 % | 100 % (max 0 m) |
| nevaio | 1 802 | 99.949 % | 0 m | 8.9e-16 | 0 | 92.6 % | 100 % (max 0 m) |
| mirage (info, not asked) | 73 152 | 99.944 % | 0 m | 4.4e-16 | 0 | 92.15 % | 100 % (max 0 m) |

* **Error distribution.** Positions are identical to the last bit in every one of the 1.5 M teacher-forced ticks and in every free-run
  tick; the 0.05 to 0.065 % of ticks that are not bitwise identical differ by 1 to 4 ulp of a velocity component (p99 = 0, max 8.9e-16 m/s;
  free-run max 1.3e-15), through the `sin/cos` difference above. These velocity ulps are far below anything that changes a later contact
  decision in the free runs (no discrete mismatch, no position difference).
* **Per scenario** (exact fraction over dust2 / whitebox): flat 99.90 to 99.94 %, stairs/ramps 99.79 to 100 % (dust2 40 869 ticks), wall contact /
  sliding 99.95 to 100 % (dust2 36 061 ticks), jump takeoff 99.80 to 99.93 %, air 99.94 to 99.96 %, landing 99.93 to 100 %, crouch 99.89 to 99.92 %,
  ladders 99.97 to 99.98 % (borgo/molo/nevaio/mirage, 50 000 ticks each), objective-locked, buy-phase frozen and dead players 100 %.
  The tables with n, exact fraction and position/velocity p99/max per scenario are printed by the test and saved in `final4_move.json`.
* GPU errors flag (`errors()`): 0 everywhere; largest candidate list 1204 (dust2 rollouts) / 1244 (bench), 52 (whitebox).

### Player collision (`gpusim/test_collide.py`)

(A) collide only: 20 000 random crowded scenes of 10 seats per map (players piled within about 1 m, a few farther; 20 % stacked in height so that
head standing happens; crouched, rising, dead, objective-locked, coincident players, scenes next to walls: Dust2 nav nodes, whitebox
box faces; start hulls never overlap geometry), one `resolve_players` call (= both pair passes) against the real
`Arena._resolve_players`. (B) movement + collision: 1500 matches x 90 ticks, 10 players that start close together and press into each other
with random held actions (jumping, crouching, locking), CPU = `MeshMover.step` for every alive player then `_resolve_players` each tick (what
`Arena._tick_inner` does with the mesh mover), GPU = `GpuMover.step` + `resolve_players` on the whole batch, free-running from the same
initial state and compared at every tick.

Part A (collide only, 20 000 scenes per map; "identical" = every x y z vx vy vz and `grounded` of all 10 seats bitwise equal):

| map | CPU reference world -> GPU setting | identical scenes | position error max | velocity error max | notes |
|---|---|---|---|---|---|
| dust2 | CPU Arena as is (no `blockers`) -> default (no wall check) | 99.995 % | 0 | 2.2e-16 m/s | 1 scene differs by 1 ulp of a velocity |
| dust2 | CPU with a mesh `blockers` shim -> `wall_check=True` | 100 % | 0 | 0 | |
| borgo | CPU `BoxWorld` -> default (wall check, `swept=False`) | 99.925 % | 1.09 m (15 scenes) | 4.3 m/s | see below |
| borgo | same, `swept=True` | 99.63 % | 1.52 m | 6.5 m/s | |
| borgo | CPU with the mesh shim -> `wall_check=True` | 99.995 % | 0 | 4.4e-16 | |
| molo | `BoxWorld` -> default / `swept=True` / mesh shim | 99.945 / 99.765 / 100 % | 0.76 / 1.07 / 0 m | 5.3 / 3.4 / 0 m/s | |
| nevaio | `BoxWorld` -> default / `swept=True` / mesh shim | 99.920 / 99.585 / 100 % | 1.41 / 1.44 / 0 m | 3.0 / 4.5 / 0 m/s | |

Grounded flags: 0 mismatches except 1 to 3 scenes per whitebox run with `BoxWorld` (the same scenes as the position differences); dead players
are never touched.

Part B (movement + collision, 1500 matches x 90 ticks, free run, compared at every tick):

| map | CPU reference world -> GPU setting | ticks with all positions bitwise equal | rollouts whose max position error stays <= 1e-9 m | worst tick error |
|---|---|---|---|---|
| dust2 | Arena as is -> default | 99.950 % | 100 % | 2.8e-14 m |
| dust2 | mesh shim -> `wall_check=True` | 99.993 % | 100 % | 7e-15 m |
| borgo | `BoxWorld` -> default / `swept=True` | 99.23 / 98.95 % | 98.53 / 98.27 % | 3.0 m |
| borgo | mesh shim | 99.930 % | 99.93 % (1 rollout of 1500 diverges to 2.5e-2 m) | 2.5e-2 m |
| molo | `BoxWorld` -> default / `swept=True` | 99.53 / 99.40 % | 99.33 / 99.20 % | 1.6 m |
| molo | mesh shim | 99.933 % | 100 % | 1.8e-14 m |
| nevaio | `BoxWorld` -> default / `swept=True` | 99.16 / 98.57 % | 98.27 / 97.73 % | 2.8 m |
| nevaio | mesh shim | 100 % | 100 % | 0 |

The whole-rollout bitwise fraction is lower (dust2 59 %, whitebox 61 to 74 %) because of the velocity ulps of the mover (above), which do not change
positions. Flag mismatches (grounded/crouch): 0 for dust2 and the shims.

### What the comparisons mean

* **dust2** is the exact Arena behaviour (no wall check: `MeshWorld` has no `blockers`), and also with the wall check against a CPU mesh `blockers` shim that
  implements the same semantic (shrunk hull box vs triangles, the mover's SAT).
* **whitebox, CPU `BoxWorld`**: what the CPU Arena does on these maps. The GPU does the same check on the triangulated boxes. 99.92 to 99.945 % of the crowded scenes
  are bitwise identical; the 0.06 to 0.08 % that are not, are pushes that end with the hull inside a solid box (point 4 under "Known gaps"). In the 90-tick
  rollouts 98.3 to 99.3 % of the matches stay within 1e-9 m for the whole run; the rest diverge after such an event or after the head-standing artefact.
* **mesh shim** on any map: the same wall-check semantic on both sides, which tests the kernel itself: 99.995 to 100 % identical scenes and positions, 99.93 to 100 % of the rollouts.

## Throughput

One R6000 (188 SMs, 1.85 GHz), time per call for all E x 10 players, players spread over the map's nav nodes with random held inputs
(mean speed 1.3 m/s, 5 % jumps, 15 % crouch), including the candidate-gather kernel and all host overhead (`tests --bench`).

Movement, `GpuMover.step` (ms per tick for all E x 10 players; M player-ticks/s in brackets; run-to-run variation is about 15 %):

| map | triangles | E = 1024 | E = 4096 | E = 16384 |
|---|---|---|---|---|
| dust2 | 239 733 | 7.4 ms (1.4 M/s) | 8.6 ms (4.8 M/s) | **18.7 ms (8.8 M/s)** |
| borgo | 1 574 | 0.27 ms (38 M/s) | 0.38 ms (107 M/s) | **1.17 ms (140 M/s)** |
| molo | 1 274 | 0.38 ms (27 M/s) | 0.51 ms (80 M/s) | **1.42 ms (116 M/s)** |
| nevaio | 1 802 | 0.32 ms (32 M/s) | 0.45 ms (92 M/s) | **1.39 ms (118 M/s)** |
| mirage (info) | 73 152 | 3.8 ms | 4.6 ms | 10.7 ms |

Collision, `resolve_players` with the default settings (ms per call; "spread" = players spread over 5 m around a nav node, a few pairs touching;
"crowd" = all 10 players of a match piled within 0.5 m, the worst case):

| map | E = 1024 spread / crowd | E = 4096 | E = 16384 |
|---|---|---|---|
| dust2 (no wall check) | 0.14 / 0.20 ms | 0.14 / 0.20 ms | 0.16 / 0.23 ms |
| borgo (wall check) | 1.1 / 3.3 ms | 1.3 / 3.6 ms | 1.4 / 3.9 ms |
| molo | 1.5 / 4.5 ms | 1.7 / 5.0 ms | 1.8 / 5.4 ms |
| nevaio | 1.5 / 3.8 ms | 1.6 / 4.0 ms | 1.5 / 4.2 ms |
| dust2 with `wall_check=True` | 14 / 53 ms | 18 / 67 ms | 21 / 75 ms |

A full tick of movement + collision at E = 16384 is therefore about 19 ms on Dust2 and 2.6 to 3.3 ms on the whitebox maps (one R6000; the rest of
the simulator comes on top). The collide kernel is one thread per match and is bound by its serial pair loop and wall checks, not by the GPU width.

Memory at E = 16384: candidate buffer 2.7 GB (`kmax = 4096`), mesh 170 MB on Dust2, 1 MB on whitebox maps.

## Known gaps

1. **Dust2 speed.** 8.8 M player-ticks/s at E = 16384 against 115 to 140 M on the whitebox maps. The step kernel of Dust2 is latency-bound by the
   slowest warps: dense parts of the mesh have up to 1200 candidate triangles per player; in a profile of E = 4096 the median warp needs 330 SAT rounds and 94 sweep
   rounds per tick, the slowest 700 to 900 and 400 to 800, and a warp serves the requests of its 32 lanes one after the other, so the time per tick is already 7 ms at E = 1024 and grows only 2.5x for 16x the players. What was tried and did not help:
   register caps for more resident warps, other block sizes, bigger scan batches, ordering the players by candidate count (clusters the heavy lanes in the same warps:
   2x slower), spreading the heavy lanes over warps (8 % faster, not kept). Not tried: per-substep candidate culling (changes results in degenerate states),
   batching more than two SAT requests per round, a 2-level candidate list.
2. **Not bit-exact.** 0.05 to 0.065 % of ticks differ in the last 1 to 4 bits of a velocity component (glibc's `sin/cos` are not correctly rounded, ours are).
   Positions never differ. A discrete rule that sits exactly on its threshold can amplify such a difference: in the 90-tick crowded rollouts one in 1500 matches
   (borgo, mesh shim) ends with a 2.5 cm position difference; single-player rollouts (150 ticks, 2000 per map) never do.
3. **Collision rule vs cs2-web.** cs2-web does not revert a push that goes into a wall: it re-runs the world collision on all moved players
   (`collide(hullFor(p), p)` at the end of `resolveAllPlayerCollisions`). The CPU Arena approximates that with the revert on `BoxWorld` and does nothing on Dust2;
   the GPU port copies the CPU Arena (as asked). The faithful version would call the mover's hull push-out for the moved players (the pieces exist in
   `move_kernels.cu`), which also removes the next two points.
4. **Hull inside a solid.** A triangle surface has no inside. (a) A push longer than the hull is wide (a locked partner leaves the other player the whole overlap, up to
   0.7 m) can end with the hull inside a solid box; `BoxWorld` blocks it, the mesh check does not see it. This is the 0.055 to 0.08 % of whitebox crowd scenes that
   differ from the CPU. `swept=True` blocks it (12 of the 15 borgo scenes and 15 of the 16 nevaio scenes that differ by default now agree with the CPU), at the price of
   71 / 82 new differing scenes per 20 000 (0.2 to 0.35 %), where a long push clips a box corner on the way. (b) The head-standing rule
   `a.z >= other.top - 0.22 and a.vz <= 0.1 -> a.z = other.top` has no upper bound (cs2-web has none either): a player standing on a ledge up to any height above
   another player's head, within 0.7 m horizontally, is snapped *down* onto that head. In a CPU rollout this put a player into a 3.6 m box (borgo, tick 79:
   z 3.6001 -> 3.1321). The GPU does the same, the mover cannot pull the player out of the solid, and with `BoxWorld` as CPU reference such a player makes
   this is one of the reasons why 0.7 to 1.7 % of the whitebox crowd rollouts diverge from the `BoxWorld` reference. An upper bound on the height difference would avoid it; that belongs in the CPU rule
   (and cs2-web), not here.
5. **Dust2 `wall_check=True` is slow** (21 ms spread, 75 ms crowd per call at E = 16384): one thread per match walks all checks in series on a mesh with
   up to 1200 candidates per box. The default (off, as the CPU) costs 0.16 ms. A per-match candidate cache would fix it if the check is ever wanted there.
6. **Mirage** works with the same code (CPU parity 99.944 %, table above) but was not validated against recordings, and the CPU `MeshMover` was not either.
   Whitebox worlds are the `BoxContact` triangulation, not the real platform mesh (not public), so they inherit the limits of `docs/movement_mesh_whitebox.md`.
7. `others=()`: the old `pinned`/`_separate` player-contact rule of `Mover` is not ported (the CPU Arena does not use it either).
8. Limits: `kmax` candidates per player (default 4096, flagged in `errors()`), 64 grid cells per query, 96 contacts per hull query, 16 players per match in
   `resolve_players`; the state must be contiguous float64/bool/int tensors of equal shape; `collide` needs `[E, N]`. One `GpuMover` per map. The first JIT build of
   the extension takes about a minute per node (cached in `$TORCH_EXTENSIONS_DIR`).
9. Not done: wiring into `gpusim/sim.py` (main session), Mirage whitebox-style validation, a faster Dust2 step.
