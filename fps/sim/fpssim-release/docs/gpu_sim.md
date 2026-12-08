# GpuSim: batched 5v5 simulator (gpusim/sim.py)

`GpuSim(map_id, E, device, seed)` steps E independent matches on one GPU; one `step()` = one 20 Hz decision = 3 physics ticks, tick
order identical to `fpssim.arena.Arena._tick_inner`. Round machine / economy / bomb / damage: `docs/gpu_rounds.md`. Movement, collision,
grenades, visibility, observations: `docs/gpu_move.md`, `docs/gpu_vis_obs.md` (other modules, called through their interfaces).

```python
from gpusim.sim import GpuSim
sim = GpuSim('dust2-cs2-v54', E=4096, device='cuda', seed=1)      # also mirage-cs2-v54 and the whitebox maps (see gaps)
sim.reset()                      # Arena.reset for all matches; sim.reset(mask=done) restarts only the masked ones (new RNG epoch)
s = sim.step(actions)            # actions: dict of [E,10] tensors (below) or sim.actions_from_json(list of 10 platform dicts per match)
s['x'], s['cash'], s['round_wins'] ...   # the state dict `sim.s` (names: gpusim/SPEC.md + gpusim/rounds.registry)
vis = sim.visibility()           # [E,10,10,3] gpusim.vis (grenade smoke aware)
sim.events(e)                    # event counters of match e (fire, hit, kill, buy, plant_*, round_*, ... see rounds_cuda.EVENTS)
```
`GpuSim(..., auto_reset=True)` restarts finished matches inside `step` (one host sync per decision); `graph=True` (default) captures snapshot +
`weapons.tick` + `stabilize` in one CUDA graph (device tick counter, `weapons.torch` temporarily proxied; state unchanged; -7 % per step on Dust2, -40 % on the whitebox maps).
`audio=True` adds `gpusim.obs.GpuAudio` with the Arena's sound schedule: `audio.snapshot` before every tick, `audio.step(prev, s, events)` after it
(events: `reload` seats, grenade `bounce`, `fire_started` = one per molotov / incgrenade detonation of the tick, `plant_complete`, `defuse_complete`,
`bomb_explode`; footsteps / jump / land come from the state, bomb beeps from the exact BEEP_SLOW / BEEP_FAST table via `bomb_planted_tick`); the module
keeps only the last tick's emitters (the platform delivers the decision tick's only). `sim.audio_emitters()` = `flush` with the burning fires
(`GpuGrenades.g['fi_pos' / 'fi_valid']`: one `fire_ambient` per fire per decision, as `Arena.step`); `sim.observe()` = vis + audio + `build_obs`
-> float32 `[E,10,OBS_DIM]`; `sim.step(actions, observe=True)` returns it directly.

## Tick (GpuSim.tick)
1. `rounds.tick_begin` : clock, buy -> live switch at +360, buy-freeze (move input 0, no jump, vx = vy = 0), weapon inputs (max speed of the
   active weapon, `can_act = live & no objective`, wanted slot, zoom request only for scoped weapons), `alive_run` mask (finished matches are frozen).
2. `GpuMover.step` then `GpuMover.resolve_players` (gpusim.move / gpusim.collide).
3. `Rounds.snapshot_weapons()` (pre-tick copy), `weapons.tick` (state machine + recoil), `Rounds.stabilize()` (keys that `weapons.tick` re-binds are copied back, the pointer table
   stays valid), then `Damage.run`: spread rays (`build_rays`), `Shooter.trace`, bullet carving of smokes, `settle` (damage, kills, knife,
   weapon-tick event counters in seat order).
4. `rounds.obj_step`: bomb pick-up, plant / defuse progress; grenades (live only): `handle_throw`, `step`, kill processing of grenade
   victims (`kill_pass`); `rounds.end_tick`: fuse, win conditions, next round (spawns, economy) and `grenades.clear` for the matches that started a round.
5. At decision boundaries: `visibility()` / `gpusim.obs` (not part of `step`, call them when needed).
Decision-boundary one-shots (`buy`, `refund`, `drop`, `pickup`) run before the 3 ticks, seats in order.

## Action tensors `[E,10]` (SPEC, all optional; defaults: 0 / False, `weapon_slot` 1, `buy refund pickup throw_kind` -1)
`move_forward move_right yaw_rate pitch_rate climb` (float), `jump crouch walk fire fire2 reload use_plant use_defuse` (bool),
`weapon_slot zoom ladder(0 none, 1 attach, 2 detach)`, `buy refund` (catalogue id, `rounds.BUY_IDS`), `drop` (0 none, 1 primary, 2 secondary,
3 bomb), `pickup` (world-item slot, K = the bomb), `throw_kind` (-1 none, 0..5 `tables.UTIL_IDS`), `throw_state` (0 idle 1 prime 2 release
3 cancel), `throw_mode` (0 full 1 lob 2 drop). `fire2` is the heavy knife damage flag (the CPU Arena never gives it to the weapon tick).
`actions_from_json`: `buy` / `refund_item_id` by kind name, `use` plant / defuse / pickup (+ `pickup_id` = slot int or 'bomb'), `ads`, `duck`, `lean` ignored.

## End-to-end parity test (gpusim/test_sim.py, test_rounds.py)
CPU `Arena` (fpssim, unchanged) vs `GpuSim`, same seeds, same action lists, per-decision comparison of: all 10 players (x y z v yaw pitch hp armor cash
crouch grounded alive helmet kit bomb objective progress active weapon, switch_until, zoom, kills, deaths, grenade counts, all weapon slots: id ammo
reserve shots shot_ready reload_until), the world items (kind, owner, weapon state), bomb (state carrier position site fuse), round machine (round index,
phase, wins, loss levels, attack team, finished, winner) and 26 event counters. Float tolerance 1e-6 (positions) / 1e-5 (velocities).
Patches live in `test_sim.py` only: counter-based RNG instead of `random.Random` (`InjRng`), bomb LOS on the mesh (`Arena.geom.los = mesh.los`),
no audio / observations, mesh and world cached across arenas.
`Director` (test_sim.py) shops randomly in the buy phase, teleports players (both sims) into facing pairs on the nav graph so that fights happen, makes
rounds end (1 hp injection), moves the carrier into a plant zone and plants, moves a defender next to the bomb and defuses, picks weapons up, drops and
refunds, optionally throws grenades.
```
python -m gpusim.test_sim --matches 4 --rounds 9 --steps 4400 --fast-buy -v        # duels + economy, Dust2
python -m gpusim.test_rounds --scenario economy|bomb|match|all --matches 4
python -m gpusim.test_sim_bench --E 4096 --skip 125 --steps 30 [--profile] [--no-graph]   # throughput
```
### Results (2026-11-17, one R6000 GPU, CPU Arena as reference; every run: 0 mismatching decisions in every compared field)
| scenario | maps / matches / decisions | what was exercised (CPU event counts) |
|---|---|---|
| economy (`test_rounds --scenario economy`) | Dust2, 4 x 125 | 99 buys, 5 refunds, 201 drops, 154 pick-ups, 178 item creations, initial cash |
| duels + grenades (`test_sim --rounds 9 --steps 4400 --fast-buy --throws`) | Dust2, 4 x 4400 (13,200 ticks) | 39 round starts, 268 kills / rewards, 2082 shots, 918 hits, 1102 drops, 499 pick-ups, 875 reloads, 2060 draws, random primes / releases of all six utilities |
| bomb (`test_rounds --scenario bomb`) | Dust2, 4 x 3888 | 16 plant starts, 14 plants, 312 defuse starts (308 cancelled), 1 defuse, 10 explosions, 12 round ends |
| full matches (`test_rounds --scenario match`) | Dust2, 4 x 12,000 (36,000 ticks) | 71 round starts, 70 round ends, 4 half-time swaps, 3 match ends (13 wins; the 4th match is at 12:10 when the run stops), 527 kills, 5163 shots, 1752 hits |
| Mirage | 2 x 900 | exact mesh (CPU `MESH_FILES` has it now) |
| whitebox borgo / nevaio | 2 x 3000 / 2 x 2929 | CPU reference patched to MeshMover on the triangulated boxes (the GPU has no axis-sweep Mover) |
| CUDA graph path (default) | Dust2 4 x 1200 and 4 x 2400 (throws), nevaio 2 x 2929 | weapons tick replayed from a graph |
Mismatch classes that this test found and that are fixed: world-item slot reuse when the list is full; the weapon state of a player killed earlier in the same
tick (`ps_*` snapshot); whitebox bullets / bomb line of sight used triangles in raw cs2-web axes instead of world axes (found by the coordinator's nevaio run, step 1488).
GPU-only counters (not compared): in the 4 x 4400 Dust2 run `void_shot` (actions of a player killed earlier in the same tick, never run by the CPU loop) = 12 / 9 / 12 / 10
and `dead_hit` (bullet hits on a player killed earlier in the same tick) = 0 / 1 / 0 / 0; nevaio 2 x 2929: void 2 / 2, dead_hit 23 / 9 (shotgun pellets after the lethal pellet).
Neither changed a compared field.
Whitebox bullets differ from the CPU in one geometric way that did not show in these runs: the CPU traces `MapGeom` (smooth wedge ramps), the GPU the triangulated
boxes (ramps as stair steps, `tools/meshmove_wb_validate.triangulate`).

### Throughput (R6000 Pro, 1 GPU, `test_sim_bench`, random actions in the live phase, grenades + collision on)
| map | E | ms per decision (3 ticks) | env-decisions / s | matches / s if a match = 20k / 40k decisions |
|---|---|---|---|---|
| Dust2 | 4096 | 22.1 (graph, default) / 23.7 (`graph=False`) | 1.85e5 / 1.73e5 | 9.3 / 4.6 |
| Dust2 | 16384 | 36.2 / 37.3 | 4.5e5 / 4.4e5 | 23 / 11 |
| nevaio | 4096 | 11.4 / 19.3 | 3.6e5 / 2.1e5 | 18 / 9 |
| nevaio | 16384 | 15.5 / 20.2 | 1.06e6 / 8.1e5 | 53 / 26 |
Per tick (synchronized, ms; Dust2 E=4096 / 16384): movement 3.7 / 8.3 (GPU bound, `gpusim.move`; whitebox 0.4 / 1.2), `weapons.tick` 4.6 / 4.4 (about 500 small ops, launch bound:
the CUDA graph removes it where movement is cheap, i.e. on the whitebox maps), `Damage.run` 0.8 (+ about 5 ms in ticks with many bullets: `shoot_k` has a latency of milliseconds per
ray when only a few thousand rays run), grenades 0.7, **all rounds kernels together < 0.15 ms** (`tick_begin`, `obj_step`, `end_tick`, `kill_pass`). A full match is about
12,000 decisions with the test director (freeze shortened); a passive match needs up to 24 x 2520 decisions (timeouts), so the matches/s columns are a range, not a measurement.

## Known gaps / assumptions
* Collision, movement, grenades, visibility, observation numbers belong to their modules; the parity above includes them as used by the sim.
* Same-tick ordering: the batched weapons tick advances every player at once; a player killed by a lower seat in the same tick is restored to its
  pre-tick weapon state (so dropped weapons, kills and events equal the CPU loop) and does not fire. Bullets of one tick see the players alive at the
  tick start (differs from the CPU only for pellets on the same line, see gpu_rounds.md).
* Finished matches freeze (`finished`, phase 3); `step` of a finished batch is a no-op for them.
* The time stamps are in the batch clock `gtick`; `t0[e]` is the clock value when match e restarted (partial reset). Obs normalisation of times must
  subtract it (`match_tick = tick - t0`).
* Whitebox maps: GpuMover = MeshMover on the triangulated boxes, the CPU Arena uses the older axis-sweep Mover there, so the parity test patches the CPU to MeshMover
  (`RefArena._load_map`); bullets / bomb line of sight use the same triangulated boxes in world axes.
