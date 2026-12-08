# GPU rounds, economy, bomb and damage (gpusim/rounds.py, rounds_cuda.py, damage.py)

Batched port of `fpssim/arena.py` (+ `economy.py`, `combat.damage`, `melee`) for E matches. Everything that is sequential by seat in the
CPU Arena runs as one CUDA thread per match (`rounds_cuda.py`); the dense parts (spread rays, bullet tracing) are per pellet.
Reference: the CPU `Arena` with injected random numbers (`gpusim/test_sim.py`, `gpusim/test_rounds.py`). Mirage is out of scope.

## Files
| file | content |
|---|---|
| `gpusim/rounds.py` | `Rounds`: tensor registry (all state, SPEC names), static tables, pointer table, `reset`, kernel wrappers, `u01_py` |
| `gpusim/rounds_cuda.py` | CUDA kernels: `init`, `tick_begin`, `one_shots`, `obj_step`, `end_tick`, `kill_pass`, `build_rays`, `settle` |
| `gpusim/damage.py` | `Damage.run(weapon_tick_output, tick)`: rows -> rays -> `Shooter.trace` -> bullet carving -> damage / kills |
| `gpusim/sim.py` | integration (see `docs/gpu_sim.md`) |

## What is ported (one-to-one with the CPU code)
* Phase machine: buy 360, live 6900, post 300 ticks; `phase` 0 buy, 1 live, 2 post, 3 finished (the CPU Arena keeps `post` after the
  match end, the platform frames say `finished`); half-time at round index 12 (side swap, `period_reset` cash events, 800 cash,
  default weapons, loss level reset); MR12: first to 13, 12:12 draw (`winner` -1).
* Spawns: attack / defend pads, the first five of a random permutation of the side's pads; bomb carrier uniformly among the five
  attackers; first attack side random. RNG: see below.
* Buy: side restriction, price, helmet price 350 after armor, armor / kit ownership, grenade limits (per type, 4 total, flash 2 per
  round), window `tick - round_start <= 1860`, buy region = union of 9 m circles around the side's spawn pads with |dz| < 3
  (`_in_buy_region`); replaced weapons are dropped as world items; the new gun is drawn (`_switch_to`: zoom 0, switch_until + 11).
* Refund: weapon (unfired, still the bought one), armor / helmet, kit, grenades (CPU quirk kept: refunds the last purchase price
  once even if two flashbangs are removed); the purchase record of a weapon dies when it is dropped.
* Drop / pick-up: weapons (full weapon state travels with the world item: ammo, reserve, shots, shot_ready, reload state, recoil
  state, inaccuracy), bomb (voluntary drop = 90 tick pick-up lock for the dropper), range rule `eye or feet <= 2.8 m`, bomb pick-up
  `< 2.3 m` + line of sight. Pick-up of a weapon drops the weapon already held in that slot.
* Objective (`_obj_step`): plant 180 ticks in a plant zone (polygon + z range from the static map), defuse 600 / 300 with kit within
  2.8 m + LOS, one actor at a time (the current defuser keeps priority), cancel on move / die / phase change, +300 plant / defuse
  bonus, fuse 2400, explosion, win by elimination (attackers dead and nothing planted, defenders dead), timeout.
  Plant / defuse start cancels the actor's reload (`WeaponSystem.cancel_reload` semantics) and zoom.
* Economy (`_end_round`): win 3250 / objective win 3500, loss bonus 1400..3400 by loss level, survivors of a timed-out attack get
  nothing, +600 planted-loss bonus for attackers after a defuse, 16000 cap, kill reward = `killReward` of the weapon (300 for
  grenades), +50 to every defender (dead or alive) when a defender kills an enemy.
* `_kill`: death tick, cancel objective, drop bomb, drop all three slots (the knife too: it stays on the floor, un-pick-able),
  kit and grenades lost, rewards.
* Round start (`_respawn`): survivors keep gear (guns are refreshed: full magazine, reset recoil / timers), the dead get the
  default pistol + knife, armor / kit / grenades lost; positions / velocity / movement mode reset; held actions reset to `{}`
  (slot default 1) for the rest of the decision, receipts cleared, `blind_until` 0.
* Damage: `combat.damage` (range decay `rangeModifier^(d/12.7)`, head multiplier, leg 0.75, armor ratio, armor absorb) times the
  penetration scale of `shoot.py`, hit list processed per pellet, shooters in seat order; the knife (`melee.trace_knife` with the
  Arena's quirks: horizontal swing, `first` always true, no wall test, targets snapshot at the start of the weapons phase).
* Spread: `accuracy` + `sample_direction` (two discs) from the pre-kick punch / penalty (`weapons.tick` outputs `ap_pitch`, `ap_yaw`,
  `pen`) and the zoom after the shot, exactly as `Arena._do_shot`.

## Random numbers (injectable)
`u01(seed, purpose, a, b, c)`: splitmix64 chain -> double in [0,1), identical in CUDA and python (`rounds.u01_py`).
Per match `seed_e = seed * 1000003 + e + epoch * E` (`Rounds.rng_seed`).
| purpose | a | b | c | use |
|---|---|---|---|---|
| 1 spread | match tick | seat*16 + pellet | 0..3 (ra, aa, rb, ab) | `sample_direction` |
| 2 spawn | round index | side*16 + pad | 0 | pad order = ascending key |
| 3 carrier | round index | 0 | 0 | `floor(u*5)` among attackers |
| 4 attack side | 0 | 0 | 0 | `floor(u*2)` |
The CPU side of the tests replaces `Arena.rng` by `InjRng` (test_sim.py) that returns the same numbers.

## Tensors added to the SPEC state (see `rounds.registry`)
* held actions `act_*` (persistent, written by `GpuSim.set_actions`), derived per tick inputs `mv_*`, `w_can_act`, `w_want`, `w_zoomreq`, `alive_run`.
* action extras: `buy` / `refund` = catalogue id in `rounds.BUY_IDS` (weapons = `WEAPON_IDS` order, then `armor helmet defusekit`, the six
  utilities, `c4`), `drop` 0 none / 1 primary / 2 secondary / 3 bomb, `pickup` = world-item slot (`K` = the bomb, -1 none).
* world items `wi_*` `[E,K]` (K = 48 default): valid, kind, owner, tick, pos, full weapon state. Slots are allocated in drop order and
  the next free slot is used when the list is full (no loss unless all K are valid, then `wi_overflow` counts).
* `nades [E,10,6]`, `nade_bought`, purchase book `pur_has / pur_price / pur_count [E,10,NB]`, `kills deaths last_fire_tick`,
  `rcpt [E,10,4,3]` (buy / refund / drop / pickup receipt: ok (-1 none, 0 failed, 1 ok), reason code (`rounds_cuda.RECEIPT_REASONS`), item).
* event counters `ev_count [E, NEV]` (`rounds_cuda.EVENTS`: fire, hit, kill, kill_reward, buy, refund, drop, pickup, item_create,
  item_destroy, cash, plant_*, defuse_*, bomb_explode, round_*, match_end, side_swap, reload_*, draw) and `hist_winner / hist_reason / hist_tick [E,32]`.

## Differences to the CPU Arena (all documented, none changes a result in the parity runs unless stated)
1. Bomb pick-up / defuse line of sight uses the platform mesh (float64 any-hit); the CPU uses the voxel approximation `MapGeom.los`
   for Dust2. The tests patch the CPU to the mesh.
2. A shooter killed by a lower seat in the same tick does not fire (as in the CPU loop); its dropped weapons carry the pre-tick
   weapon state (`ps_*` snapshot), so the dead player's state is bit-equal to the CPU.
3. Bullets of one tick are traced against the players alive at the start of the tick (the CPU removes a player killed by an earlier
   pellet / seat from the hit list of later pellets: only visible for pellets on exactly the same line, e.g. shotgun pellets
   through a player that an earlier pellet of the same shot killed). The damage stage skips dead victims, as the CPU. The event counters
   `void_shot` (actions of a player killed earlier in the same tick, never run by the CPU loop) and `dead_hit` (bullet hits on a player already
   dead in this tick) count how often cases 2 and 3 occur; they are GPU-only and not compared with the CPU (numbers in docs/gpu_sim.md).
4. Item ids are world-item slots, not strings; the platform's `refund_item_id` by item id is not supported (kind only).
5. The CPU never sets `Player.throw_primed`, so priming a grenade does not block firing; the GPU port follows (`can_act = live & no objective`).
6. `fire2` is not given to the weapon tick (the CPU Arena does not either): a heavy knife swing is a normal swing with heavy damage.
7. Whitebox buy zones are the spawn-pad circles (assumption of the CPU code), the `plant_zones` polygons are used when present.
8. Action validation (`Arena.validate_action` fault handling) is not ported: tensors are always valid.

## Parity results
See `docs/gpu_sim.md` (end-to-end) for the commands and the numbers.
