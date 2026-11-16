"""Gym-style RL env over the FPS Lab (local approximation, CPU).

One learner seat is controlled by the caller; the other nine seats are driven by
NPC policies (builtin scripts, the official v2 example, or the group's v3.1).

Design notes
------------
* The lab freezes all ten observations before any action is applied, so the env
  mirrors `runner.run_match` exactly (observe all -> act -> step).
* Reward is split into three layers, following common practice for 3D shooters
  (ViZDoom-style kill/health terms, OpenAI-Five-style damage terms) plus
  potential-based shaping (Ng et al. 1999) so that shaping cannot change the
  optimal policy:
    damage dealt / taken, kills / deaths, round win/loss, distance potential.
* `frames`/`events` from AGX are NOT used here: this is the local approximation.
  Any number produced by this env is a local number, never an AGX result.
"""
import importlib.util
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
LAB = HERE.parent / "pr25new" / "tools" / "fpslab"
sys.path.insert(0, str(LAB))
sys.path.insert(0, str(HERE))

from fpslab.engine import Config, World          # noqa: E402
from fpslab.maps import Map                      # noqa: E402
from fpslab.policies import BUILTINS, Policy as ScriptPolicy  # noqa: E402
import fps_features                              # noqa: E402

AGENT_FILES = {
    "official-v2": LAB / "agents" / "official_v2.py",
    "peer-how-v31": LAB / "agents" / "peer_how_v31.py",
}


def _load_agent_module(path):
    spec = importlib.util.spec_from_file_location("npc_" + path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FileAgent:
    """In-process wrapper for an `init(context)` / `act(observation)` agent file."""

    def __init__(self, path, seat, seed):
        self.mod = _load_agent_module(Path(path))
        self.mod.init({"seed": seed, "seat": seat, "role": 0,
                       "weights_dir": str(Path(path).parent)})

    def act(self, obs):
        return self.mod.act(obs)


class PPOAgent:
    """NPC driven by a trained PolicyNet checkpoint (torch, CPU).

    Self-play: checkpoints are sampled from an opponent pool so the learner does not
    overfit a single opponent. Uses the same observation the learner uses.
    """

    def __init__(self, ckpt, seat, seed, deterministic=True):
        import torch
        from policy_net import PolicyNet, act_one
        self._act_one = act_one
        sd = torch.load(ckpt, map_location="cpu", weights_only=True)
        self.obs_dim = int(sd["trunk.0.weight"].shape[1])
        if sd.get("value.weight") is not None and sd["value.weight"].shape[0] != 4:
            reps = 4 // max(1, sd["value.weight"].shape[0])
            sd["value.weight"] = sd["value.weight"].repeat(reps, 1)[:4]
            sd["value.bias"] = sd["value.bias"].repeat(reps)[:4]
        self.pol = PolicyNet(obs_dim=self.obs_dim)
        self.pol.load_state_dict(sd)
        self.pol.eval()
        self.deterministic = deterministic
        self.ckpt = str(ckpt)

    def act(self, obs):
        if len(obs) != self.obs_dim:
            raise ValueError(f"NPC checkpoint expects {self.obs_dim}-dim obs, env gives {len(obs)}; "
                             f"retrain the checkpoint with the current feature layout")
        action, _, _, _ = self._act_one(self.pol, obs, deterministic=self.deterministic)
        return action




class HidingBot:
    """Opponent that breaks line of sight: moves away from visible enemies and only
    fires when the enemy is very close. Used to diversify the opponent pool."""

    def __init__(self, seat=0, seed=0):
        self.seat = seat

    def act(self, raw):
        me = raw["me"]
        vis = raw.get("visible") or []
        a = {"weapon_slot": 0 if (me.get("weapons") or [None])[0] else 1}
        if vis:
            e = min(vis, key=lambda v: (v["x"] - me["x"]) ** 2 + (v["y"] - me["y"]) ** 2)
            dx, dy = e["x"] - me["x"], e["y"] - me["y"]
            d = math.hypot(dx, dy)
            away = math.atan2(-dy, dx) + math.pi      # face away from the enemy
            rel = (away - (me.get("yaw") or 0.0) + math.pi) % (2 * math.pi) - math.pi
            a["yaw_rate"] = max(-1, min(1, rel / 0.15))
            a["move_forward"] = 0.9
            a["crouch"] = True
            if d < 4.0:
                toward = (math.atan2(-dy, dx) - (me.get("yaw") or 0.0) + math.pi) % (2 * math.pi) - math.pi
                a["yaw_rate"] = max(-1, min(1, toward / 0.15))
                a["fire"] = abs(toward) < 0.12
        else:
            a["move_forward"] = 0.6
        return a


class EvasiveBot:
    """Opponent that keeps its distance and fires when aligned."""

    def __init__(self, seat=0, seed=0):
        self.seat = seat

    def act(self, raw):
        me = raw["me"]
        vis = raw.get("visible") or []
        a = {"weapon_slot": 0 if (me.get("weapons") or [None])[0] else 1}
        if vis:
            e = min(vis, key=lambda v: (v["x"] - me["x"]) ** 2 + (v["y"] - me["y"]) ** 2)
            dx, dy = e["x"] - me["x"], e["y"] - me["y"]
            d = math.hypot(dx, dy)
            toward = (math.atan2(-dy, dx) - (me.get("yaw") or 0.0) + math.pi) % (2 * math.pi) - math.pi
            if d > 18:
                a["move_forward"] = 0.7
            elif d < 10:
                a["move_forward"] = -0.7
            a["yaw_rate"] = max(-1, min(1, toward / 0.15))
            a["fire"] = abs(toward) < 0.10
        else:
            a["move_forward"] = -0.3
        return a


class Env:
    """Single-seat control; episode ends at match end or when the learner dies."""

    REWARD = dict(dmg_dealt=0.010, dmg_taken=0.005, kill=1.0, death=-1.0,
                  round_win=2.0, round_loss=-2.0, potential=0.005, step=0.001)
    # per-head weights depend on side and bomb state (attack/defend x pre/post plant)
    HEAD_WEIGHTS = {
        ("attack", False): dict(dmg=0.5, obj=1.0, surv=0.2, win=1.0),
        ("attack", True):  dict(dmg=1.0, obj=1.0, surv=0.5, win=1.0),
        ("defend", False): dict(dmg=0.5, obj=1.0, surv=0.2, win=1.0),
        ("defend", True):  dict(dmg=1.0, obj=1.0, surv=0.3, win=1.0),
    }

    def __init__(self, map_name="molo", seed=0, learner_seat=0,
                 npc_pool=("official-v2", "baseline", "cautious"),
                 win_target=2, live_seconds=30.0, terminate_on_death=True,
                 sound_model="spatial", curriculum="full", duel_gap=6.0, duel_gap_range=None, fire_gate=None,
                 stagger2=None, semi_auto_adapter=True,
                 force_carrier=False,
                 weight_profile=None, rng=None):
        self.map_name = map_name
        self.map = Map(map_name)
        self.seed = seed
        self.rng = rng or np.random.default_rng(seed)
        self.learner_seat = learner_seat
        self.learner_team = learner_seat // 5
        self.npc_pool = list(npc_pool)
        self.cfg_dict = dict(map=map_name, seed=seed, preset="quick", win_target=win_target,
                             buy_seconds=2.0, live_seconds=live_seconds, post_seconds=1.0,
                             plant_seconds=2.0, fuse_seconds=20.0, kit_seconds=3.0,
                             no_kit_seconds=6.0, sound_model=sound_model)
        self.terminate_on_death = terminate_on_death
        self.curriculum = curriculum
        self.duel_gap = duel_gap
        self.weight_profile = weight_profile or ("combat" if curriculum != "full" else "objective")
        self.duel_gap_range = duel_gap_range
        self.fire_gate = fire_gate
        self.trigger_tap = False
        self.semi_auto_adapter = semi_auto_adapter
        self.stagger2 = stagger2
        self._fire_latch = False
        self.force_carrier = force_carrier
        self._last_round = -1
        self.world = None
        self.npcs = []
        self.decisions = 0
        self.episode_return = 0.0
        self.done = True
        self.mem = np.zeros(5, dtype=np.float32)
        self._mem_age = 5.0

    # ---------- helpers ----------
    def _goal_from_obs(self, raw):
        """Objective position derivable from the LEGAL observation only.

        The actor must not see the hidden bomb position from the simulator: when
        `raw.bomb.position` is absent we fall back to the public map geometry and the
        (legal) round index. Reward/diagnostics may still use world state, but those
        are computed separately.
        """
        bomb = raw.get("bomb") or {}
        if bomb.get("state") == "planted" and bomb.get("position"):
            pos = bomb["position"]
            return pos[0], pos[1]
        sites = self.map.sites
        idx = int(raw.get("round_index") or 0) % len(sites)
        c = sites[idx]["center"]
        return c[0], c[1]

    def _objective(self, world, seat):
        p = world.players[seat]
        bomb = world.bomb
        if bomb.get("state") == "planted" and bomb.get("position"):
            return bomb["position"]
        sites = self.map.sites
        if p["team"] == world.attack_team:
            return sites[world.round % len(sites)]["center"]
        return sites[world.round % len(sites)]["center"]

    def _potential(self, world, seat):
        p = world.players[seat]
        goal = self._objective(world, seat)
        d = math.hypot(goal[0] - p["x"], goal[1] - p["y"])
        return -self.REWARD["potential"] * d

    def _stage_duel(self):
        """Curriculum aid: place the learner and one enemy inside a bombsite so that
        contact happens on every episode. This is a local training device only; it is
        NOT part of the platform rules and must be stated as such."""
        w = self.world
        site = self.map.sites[w.round % len(self.map.sites)]
        cx, cy, cz = site["center"]
        g = self.duel_gap
        learner = w.players[self.learner_seat]
        enemy = next(p for p in w.players if p["team"] != self.learner_team)
        self._place_pair_with_los(learner["seat"], enemy["seat"], cx, cy, cz, g)
        self.duel_enemy = enemy["seat"]
    def _stage_teams(self, mode):
        """Curriculum: put both teams on opposite ends of a bombsite so contact is
        frequent. Local training device only, not a platform rule."""
        w = self.world
        site = self.map.sites[w.round % len(self.map.sites)]
        cx, cy, cz = site["center"]
        n = 2 if mode == "2v2" else 5
        g = self.duel_gap
        ours = [p for p in w.players if p["team"] == self.learner_team][:n]
        theirs = [p for p in w.players if p["team"] != self.learner_team][:n]
        if ours and theirs:
            self._place_pair_with_los(ours[0]["seat"], theirs[0]["seat"], cx, cy, cz, g)
            ax, ay = ours[0]["x"], ours[0]["y"]
            bx, by = theirs[0]["x"], theirs[0]["y"]
        else:
            ax, ay, bx, by = cx - g / 2.0, cy, cx + g / 2.0, cy
        for group, (px, py) in ((ours, (ax, ay)), (theirs, (bx, by))):
            for i, p in enumerate(group):
                if i == 0:
                    continue
                p.update(x=px, y=py + i * 1.6, z=cz + 0.05, vx=0.0, vy=0.0)
                p["yaw"] = math.atan2(-(by - ay), bx - ax) if group is ours else math.atan2(-(ay - by), ax - bx)
        if self.stagger2 and len(theirs) > 1:
            import math as _m
            import numpy as _np
            a0, b0 = ours[0], theirs[1]
            vx, vy = b0["x"] - a0["x"], b0["y"] - a0["y"]
            n = _m.hypot(vx, vy) or 1.0
            b0.update(x=a0["x"] + vx / n * self.stagger2, y=a0["y"] + vy / n * self.stagger2,
                      z=a0["z"] + 0.05, vx=0.0, vy=0.0)
            b0["yaw"] = _m.atan2(-(a0["y"] - b0["y"]), a0["x"] - b0["x"])
        self.staged_theirs = [p["seat"] for p in theirs]
    def _stage_plant(self):
        """Curriculum: learner is the attacker carrying the bomb, standing inside a
        bombsite with the other nine players parked far away. Used to verify the
        plant chain (interaction_ready -> plant_progress -> plant_complete)."""
        w = self.world
        site = self.map.sites[0]
        cx, cy, cz = site["center"]
        learner = w.players[self.learner_seat]
        learner.update(x=cx, y=cy, z=cz + 0.05, vx=0.0, vy=0.0, yaw=0.0, alive=True)
        learner["carrying_bomb"] = True
        w.bomb.update(state="held", carrier=self.learner_seat, position=None,
                      planter=None, plant_progress=0)
        for q in w.players:
            if q["seat"] != self.learner_seat:
                q["carrying_bomb"] = False
                x, y, z = w.map.spawn_zones[q["team"] % len(w.map.spawn_zones)]["pads"][0]["position"] \
                    if hasattr(w.map, "spawn_zones") else (cx + 40.0, cy + 40.0, cz)
                q.update(x=float(x), y=float(y), z=float(z), vx=0.0, vy=0.0)

    def _assign_bomb_to_learner(self):
        """Training/eval device: make the learner the carrier so the plant chain can be
        measured in full matches (otherwise an NPC teammate usually carries)."""
        w = self.world
        me = w.players[self.learner_seat]
        if me["team"] != w.attack_team or not me.get("alive"):
            return
        for q in w.players:
            q["carrying_bomb"] = False
        me["carrying_bomb"] = True
        w.bomb.update(state="held", carrier=self.learner_seat, position=None,
                      planter=None, plant_progress=0)

    def _sight_between(self, a_seat, b_seat):
        w = self.world
        a, b = w.players[a_seat], w.players[b_seat]
        eye = [a["x"], a["y"], a["z"] + 1.62]
        return self.map.sight(eye, [b["x"], b["y"], b["z"] + 1.18])

    def _place_pair_with_los(self, a_seat, b_seat, cx, cy, cz, gap):
        """Place two players `gap` apart around (cx, cy) on a bearing that has LOS."""
        import math as _m
        best = None
        for k in range(8):
            th = k * _m.pi / 4.0
            dx, dy = _m.cos(th) * gap / 2.0, _m.sin(th) * gap / 2.0
            w = self.world
            a, b = w.players[a_seat], w.players[b_seat]
            ax, ay = cx - dx, cy - dy
            bx, by = cx + dx, cy + dy
            a.update(x=ax, y=ay, z=cz + 0.05, vx=0.0, vy=0.0)
            b.update(x=bx, y=by, z=cz + 0.05, vx=0.0, vy=0.0)
            a["yaw"] = _m.atan2(-(by - ay), bx - ax)
            b["yaw"] = _m.atan2(-(ay - by), ax - bx)
            if self._sight_between(a_seat, b_seat):
                return True
            best = (ax, ay, bx, by)
        return False

    def _semi_auto_action(self, action, seat):
        """Turn a held `fire` into press edges aligned with the weapon's readiness."""
        if not self.semi_auto_adapter:
            return action
        p = self.world.players[seat]
        gun = p["weapons"][p["active_slot"]] if p["active_slot"] < len(p["weapons"]) else None
        if not gun or gun.get("id") == "knife":
            return action
        cat = None
        try:
            from fpslab.engine import CATALOG
            cat = CATALOG.get(gun.get("id"))
        except Exception:
            cat = None
        if cat is not None and cat.get("automatic"):
            return action
        ready = (gun.get("ammo", 0) > 0 and not gun.get("reload_until")
                 and self.world.tick >= max(gun.get("shot_ready", 0), p.get("switch_until", 0)))
        action = dict(action)
        if gun.get("trigger_pressed"):
            action["fire"] = False          # release so the next press is an edge
        elif action.get("fire") and ready:
            action["fire"] = True           # press exactly when the gun can fire
        else:
            action["fire"] = False
        return action

    def _gate_fire(self, action, raw):
        """Suppress fire unless the aim error to the nearest visible enemy is small."""
        if not self.fire_gate or not action.get("fire"):
            return action
        tol_yaw, tol_pitch = self.fire_gate
        me = raw["me"]
        vis = raw.get("visible") or []
        if not vis:
            return action
        e = min(vis, key=lambda v: (v["x"] - me["x"]) ** 2 + (v["y"] - me["y"]) ** 2)
        dx, dy = e["x"] - me["x"], e["y"] - me["y"]
        dist = math.hypot(dx, dy)
        yaw_err = abs((math.atan2(-dy, dx) - me["yaw"] + math.pi) % (2 * math.pi) - math.pi)
        z = e["z"] + (1.18 * (0.6 if e.get("crouch") else 1.0))
        eye = me["z"] + (0.95 if me.get("crouch") else 1.62)
        pitch_err = abs(math.atan2(z - eye, max(0.1, dist)) - me["pitch"])
        if yaw_err > tol_yaw or pitch_err > tol_pitch:
            action = dict(action)
            action["fire"] = False
        return action

    def _hp_snapshot(self):
        return {q["seat"]: (q["hp"], q["alive"], q["team"]) for q in self.world.players}

    def _zone_of(self, player):
        best = None
        for site in self.map.sites:
            cx, cy = site["center"][0], site["center"][1]
            d = math.hypot(player["x"] - cx, player["y"] - cy)
            if d <= site["radius"] and (best is None or d < best[0]):
                best = (d, site["id"])
        return best[1] if best else None

    def _obs(self):
        raw = self.world.observe(self.learner_seat, first=self.decisions == 0)
        # enrich teammates to the platform shape (zone + full equipment list) so the
        # teammate-aware rules are testable locally
        for entry in raw.get("teammates") or []:
            q = self.world.players[entry["seat"]]
            entry["zone"] = self._zone_of(q)
            entry["equipment"] = [g["id"] for g in q["weapons"] if g]
        raw["me"]["equipment"] = [g["id"] for g in self.world.players[self.learner_seat]["weapons"] if g]
        self._update_memory(raw)
        base = np.asarray(fps_features.encode(raw), dtype=np.float32)
        return np.concatenate([base, self._objective_features(raw), self.mem]), raw

    def _objective_features(self, raw):
        """4 dims the platform makes derivable on your own: bearing to the objective
        (sin, cos), normalised distance, and whether the weapon can fire now.
        Uses only the static map + own observation."""
        me = raw["me"]
        goal = self._goal_from_obs(raw)
        dx = goal[0] - me["x"]
        dy = goal[1] - me["y"]
        dist = math.hypot(dx, dy)
        rel = (math.atan2(-dy, dx) - (me.get("yaw") or 0.0) + math.pi) % (2 * math.pi) - math.pi
        gun = (me.get("weapons") or [None])[int(me.get("active_slot", 1) or 0)]
        ready = 1.0 if (gun and (gun.get("shot_ready") or 0) <= raw.get("match_tick", 0)
                        and gun.get("ammo") and not gun.get("reload_until")) else 0.0
        return np.asarray([math.sin(rel), math.cos(rel), min(1.0, dist / 65.0), ready],
                          dtype=np.float32)

    def _update_memory(self, raw):
        """Explicit memory: the platform never sends `last_seen`, so the policy must
        carry it. 5 dims = relative offset (x, y, z), age/5s, has-memory flag."""
        me = raw["me"]
        vis = raw.get("visible") or []
        if vis:
            e = min(vis, key=lambda v: (v["x"] - me["x"]) ** 2 + (v["y"] - me["y"]) ** 2)
            self.mem[0] = (e["x"] - me["x"]) / 65.0
            self.mem[1] = (e["y"] - me["y"]) / 65.0
            self.mem[2] = (e["z"] - me["z"]) / 3.0
            self._mem_age = 0.0
            self.mem[4] = 1.0
        else:
            self._mem_age = min(5.0, self._mem_age + 0.05)
        self.mem[3] = self._mem_age / 5.0

    def _npc_action(self, seat, obs):
        npc = self.npcs[seat]
        if isinstance(npc, PPOAgent):
            return npc.act(self._encode_for(seat, obs))
        return npc.act(obs)

    def _encode_for(self, seat, raw):
        """Same layout as the learner: 56 features + 4 objective/readiness + 5 memory.
        NPC memory is kept per seat so a PPO opponent sees the same structure it was
        trained with."""
        base = np.asarray(fps_features.encode(raw), dtype=np.float32)
        me = raw["me"]
        goal = self._goal_from_obs(raw)
        dx, dy = goal[0] - me["x"], goal[1] - me["y"]
        dist = math.hypot(dx, dy)
        rel = (math.atan2(-dy, dx) - (me.get("yaw") or 0.0) + math.pi) % (2 * math.pi) - math.pi
        gun = (me.get("weapons") or [None])[int(me.get("active_slot", 1) or 0)]
        ready = 1.0 if (gun and (gun.get("shot_ready") or 0) <= raw.get("match_tick", 0)
                        and gun.get("ammo") and not gun.get("reload_until")) else 0.0
        obj = np.asarray([math.sin(rel), math.cos(rel), min(1.0, dist / 65.0), ready],
                         dtype=np.float32)
        mem = self.npc_mem[seat]
        vis = raw.get("visible") or []
        if vis:
            e = min(vis, key=lambda v: (v["x"] - me["x"]) ** 2 + (v["y"] - me["y"]) ** 2)
            mem[0] = (e["x"] - me["x"]) / 65.0
            mem[1] = (e["y"] - me["y"]) / 65.0
            mem[2] = (e["z"] - me["z"]) / 3.0
            self.npc_age[seat] = 0.0
            mem[4] = 1.0
        else:
            self.npc_age[seat] = min(5.0, self.npc_age[seat] + 0.05)
        mem[3] = self.npc_age[seat] / 5.0
        return np.concatenate([base, obj, mem])

    # ---------- gym-ish API ----------
    def reset(self, seed=None):
        if seed is not None:
            self.seed = seed
            self.rng = np.random.default_rng(seed)
        self.cfg_dict["seed"] = self.seed
        cfg = Config.from_dict(self.cfg_dict)
        self.world = World(cfg, self.map)
        self.npcs = []
        for seat in range(10):
            if seat == self.learner_seat:
                self.npcs.append(None)
                continue
            name = self.npc_pool[seat % len(self.npc_pool)]
            if name.startswith("ppo:"):
                self.npcs.append(PPOAgent(name[4:], seat, self.seed))
            elif name in AGENT_FILES:
                self.npcs.append(FileAgent(AGENT_FILES[name], seat, self.seed))
            elif name in BUILTINS:
                self.npcs.append(ScriptPolicy(self.map, name))
            elif name == "hiding":
                self.npcs.append(HidingBot(seat, self.seed))
            elif name == "evasive":
                self.npcs.append(EvasiveBot(seat, self.seed))
            else:
                raise ValueError("unknown npc: " + name)
        self.decisions = 0
        self.episode_return = 0.0
        self.done = False
        if self.duel_gap_range:
            lo, hi = self.duel_gap_range
            self.duel_gap = float(self.rng.uniform(lo, hi))
        self.mem = np.zeros(5, dtype=np.float32)
        self._mem_age = 5.0
        self.duel_enemy = None
        self.staged_theirs = []
        self.npc_mem = {s: np.zeros(5, dtype=np.float32) for s in range(10)}
        self.npc_age = {s: 5.0 for s in range(10)}
        if self.curriculum == "duel":
            self._stage_duel()
        elif self.curriculum in ("2v2", "site5v5"):
            self._stage_teams(self.curriculum)
        elif self.curriculum == "plant":
            self._stage_plant()
        if self.force_carrier:
            self._assign_bomb_to_learner()
        self._last_round = self.world.round
        self._ev_idx = len(self.world.events)
        self._prev = self._hp_snapshot()
        self._prev_pot = self._potential(self.world, self.learner_seat)
        self._prev_wins = list(self.world.wins)
        self._prev_kills = self.world.players[self.learner_seat]["kills"]
        self._prev_deaths = self.world.players[self.learner_seat]["deaths"]
        _goal0 = self._objective(self.world, self.learner_seat)
        _p0 = self.world.players[self.learner_seat]
        self._prev_phi = -min(1.0, math.hypot(_goal0[0] - _p0["x"], _goal0[1] - _p0["y"]) / 65.0)
        self._was_planted = self.world.bomb.get("state") == "planted"
        self._rounds_seen = 0
        obs, raw = self._obs()
        return obs, {"raw": raw, "seat": self.learner_seat, "team": self.learner_team}

    def step(self, action):
        world = self.world
        obs_all = [world.observe(i, first=self.decisions == 0) for i in range(10)]
        actions = []
        for seat in range(10):
            if seat == self.learner_seat:
                actions.append(action)
            else:
                actions.append(self._npc_action(seat, obs_all[seat]))
        learner_action = self._gate_fire(actions[self.learner_seat], obs_all[self.learner_seat])
        # trigger semantics are an engine property: apply to every seat, not just the learner
        all_actions = {s: self._semi_auto_action(a, s) for s, a in enumerate(actions)}
        learner_action = all_actions[self.learner_seat]
        if self.trigger_tap and learner_action.get("fire"):
            if self._fire_latch:
                learner_action = dict(learner_action)
                learner_action["fire"] = False      # release the trigger for one decision
                self._fire_latch = False
            else:
                self._fire_latch = True
        else:
            self._fire_latch = False
        actions = [all_actions[s] for s in range(len(actions))]
        actions[self.learner_seat] = learner_action
        before = self._hp_snapshot()
        world.step(actions)
        self.decisions += 1

        if self.force_carrier and world.round != self._last_round:
            self._last_round = world.round
            if world.bomb.get("state") != "planted":
                self._assign_bomb_to_learner()
        after = self._hp_snapshot()
        seat = self.learner_seat
        team = self.learner_team
        r_heads = dict(dmg=0.0, obj=0.0, surv=0.0, win=0.0)
        # --- head 1: damage ---
        # Credit only damage the learner actually dealt / took. Summing every enemy's
        # HP loss also counted teammates' damage, which let the learner "lie flat" and
        # still collect the damage head.
        new_events0 = world.events[self._ev_idx:]
        dealt = sum(float(e.get("hp_damage") or 0.0) for e in new_events0
                    if e.get("type") == "hit" and e.get("player") == seat)
        taken = sum(float(e.get("hp_damage") or 0.0) for e in new_events0
                    if e.get("type") == "hit" and e.get("target") == seat)
        kills = world.players[seat]["kills"]
        deaths = world.players[seat]["deaths"]
        r_heads["dmg"] += self.REWARD["dmg_dealt"] * dealt
        r_heads["dmg"] -= self.REWARD["dmg_taken"] * taken
        r_heads["dmg"] += self.REWARD["kill"] * max(0, kills - self._prev_kills)
        # hit-efficiency shaping: reward hits, charge for shots that miss
        new_events = world.events[self._ev_idx:]
        self._ev_idx = len(world.events)
        my_fires = sum(1 for e in new_events if e.get("type") == "fire" and e.get("player") == seat)
        my_hits = sum(1 for e in new_events if e.get("type") == "hit" and e.get("player") == seat)
        if my_fires or my_hits:
            r_heads["dmg"] += 0.02 * my_hits - 0.006 * my_fires
        my_heads = sum(1 for e in new_events
                       if e.get("type") == "hit" and e.get("player") == seat and e.get("part") == "head")
        if my_heads:
            r_heads["dmg"] += 0.5 * my_heads
        if action.get("fire") and not (obs_all[seat].get("visible") or []):
            r_heads["dmg"] -= 0.0005        # ammo discipline

        # --- head 2: objective (phase-aware) ---
        side = "attack" if world.players[seat]["team"] == world.attack_team else "defend"
        planted_now = world.bomb.get("state") == "planted"
        goal = self._objective(world, seat)
        dist_goal = math.hypot(goal[0] - world.players[seat]["x"], goal[1] - world.players[seat]["y"])
        phi = -min(1.0, dist_goal / 65.0)
        r_heads["obj"] += 0.995 * phi - self._prev_phi
        self._prev_phi = phi
        # discrete objective events (plant / defuse / explosion), once each
        if planted_now and not self._was_planted:
            r_heads["obj"] += 1.5 if side == "attack" else -0.5
        self._was_planted = planted_now
        while self._rounds_seen < len(world.round_history):
            reason = world.round_history[self._rounds_seen].get("reason")
            self._rounds_seen += 1
            if reason == "bomb_explode":
                r_heads["obj"] += 2.0 if side == "attack" else -2.0
            elif reason == "defuse":
                r_heads["obj"] += 2.0 if side == "defend" else -1.5

        # --- head 3: survival ---
        alive_now = world.players[seat]["alive"]
        if alive_now:
            r_heads["surv"] += self.REWARD["step"]
        if deaths > self._prev_deaths:
            r_heads["surv"] += self.REWARD["death"]

        # --- head 4: round outcome ---
        wins = world.wins
        if wins != self._prev_wins:
            d_ours = wins[team] - self._prev_wins[team]
            d_theirs = wins[1 - team] - self._prev_wins[1 - team]
            r_heads["win"] += self.REWARD["round_win"] * d_ours
            r_heads["win"] += self.REWARD["round_loss"] * d_theirs
            self._prev_wins = list(wins)

        self._prev_kills, self._prev_deaths = kills, deaths
        if self.weight_profile == "combat":
            # staged combat: only own combat actions pay. Objective progress lets the
            # learner walk to the site instead of fighting, and team-win rewards pay it for
            # an NPC teammate's kills ("lying flat" arbitrage).
            w = dict(dmg=1.0, obj=0.0, surv=0.2, win=0.0)
        else:
            w = self.HEAD_WEIGHTS[(side, bool(planted_now))]
        r = sum(w[k] * r_heads[k] for k in r_heads)
        alive = world.players[seat]["alive"]
        self.done = bool(world.finished) or (self.terminate_on_death and not alive)
        if self.curriculum == "duel" and self.duel_enemy is not None and not world.players[self.duel_enemy]["alive"]:
            self.done = True
        if self.staged_theirs and all(not world.players[s]["alive"] for s in self.staged_theirs):
            self.done = True
        if self.curriculum == "plant" and world.bomb.get("state") == "planted":
            self.done = True
        self.episode_return += r
        obs, raw = self._obs()
        info = {"decisions": self.decisions, "alive": alive, "round": world.round,
                "wins": list(world.wins), "kills": kills, "deaths": deaths,
                "damage": world.players[seat]["damage"], "raw": raw,
                "heads": r_heads, "weights": w,
                "round_win": None if not world.finished else world.winner == team}
        return obs, float(r), self.done, info

    def close(self):
        self.world = None
