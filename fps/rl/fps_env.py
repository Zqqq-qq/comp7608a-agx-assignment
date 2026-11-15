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


class Env:
    """Single-seat control; episode ends at match end or when the learner dies."""

    REWARD = dict(dmg_dealt=0.010, dmg_taken=0.005, kill=1.0, death=-1.0,
                  round_win=2.0, round_loss=-2.0, potential=0.005, step=0.0)

    def __init__(self, map_name="molo", seed=0, learner_seat=0,
                 npc_pool=("official-v2", "baseline", "cautious"),
                 win_target=2, live_seconds=30.0, terminate_on_death=True,
                 sound_model="spatial", curriculum="full", duel_gap=6.0, rng=None):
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
        self.world = None
        self.npcs = []
        self.decisions = 0
        self.episode_return = 0.0
        self.done = True
        self.mem = np.zeros(5, dtype=np.float32)
        self._mem_age = 5.0

    # ---------- helpers ----------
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
        learner.update(x=cx - g / 2.0, y=cy, z=cz + 0.1, vx=0.0, vy=0.0)
        enemy.update(x=cx + g / 2.0, y=cy, z=cz + 0.1, vx=0.0, vy=0.0)
        learner["yaw"] = math.atan2(-(enemy["y"] - learner["y"]), enemy["x"] - learner["x"])
        enemy["yaw"] = math.atan2(-(learner["y"] - enemy["y"]), learner["x"] - enemy["x"])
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
        for group, x in ((ours, cx - g / 2.0), (theirs, cx + g / 2.0)):
            for i, p in enumerate(group):
                p.update(x=x, y=cy + (i - (len(group) - 1) / 2.0) * 1.6, z=cz + 0.1,
                         vx=0.0, vy=0.0, yaw=0.0 if x < cx else math.pi)
        self.staged_theirs = [p["seat"] for p in theirs]
    def _hp_snapshot(self):
        return {q["seat"]: (q["hp"], q["alive"], q["team"]) for q in self.world.players}

    def _obs(self):
        raw = self.world.observe(self.learner_seat, first=self.decisions == 0)
        self._update_memory(raw)
        base = np.asarray(fps_features.encode(raw), dtype=np.float32)
        return np.concatenate([base, self._objective_features(raw), self.mem]), raw

    def _objective_features(self, raw):
        """4 dims the platform makes derivable on your own: bearing to the objective
        (sin, cos), normalised distance, and whether the weapon can fire now.
        Uses only the static map + own observation."""
        me = raw["me"]
        goal = self._objective(self.world, self.learner_seat)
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
        goal = self._objective(self.world, seat)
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
            else:
                raise ValueError("unknown npc: " + name)
        self.decisions = 0
        self.episode_return = 0.0
        self.done = False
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
        self._prev = self._hp_snapshot()
        self._prev_pot = self._potential(self.world, self.learner_seat)
        self._prev_wins = list(self.world.wins)
        self._prev_kills = self.world.players[self.learner_seat]["kills"]
        self._prev_deaths = self.world.players[self.learner_seat]["deaths"]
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
        before = self._hp_snapshot()
        world.step(actions)
        self.decisions += 1

        after = self._hp_snapshot()
        seat = self.learner_seat
        team = self.learner_team
        r = 0.0
        # damage dealt to enemies / taken by learner
        dealt = 0.0
        taken = 0.0
        for s2, (hp2, alive2, team2) in after.items():
            hp1, alive1, _ = before[s2]
            if team2 != team:
                dealt += max(0.0, hp1 - hp2)
            elif s2 == seat:
                taken += max(0.0, hp1 - hp2)
        r += self.REWARD["dmg_dealt"] * dealt
        r -= self.REWARD["dmg_taken"] * taken
        if action.get("fire") and not (obs_all[seat].get("visible") or []):
            r -= 0.0005   # ammo discipline: do not spray with nothing in sight
        # kills / deaths of the learner
        kills = world.players[seat]["kills"]
        deaths = world.players[seat]["deaths"]
        r += self.REWARD["kill"] * max(0, kills - self._prev_kills)
        if deaths > self._prev_deaths:
            r += self.REWARD["death"]
        self._prev_kills, self._prev_deaths = kills, deaths
        # round outcome: credit our wins, penalise the opponent's wins
        wins = world.wins
        if wins != self._prev_wins:
            d_ours = wins[team] - self._prev_wins[team]
            d_theirs = wins[1 - team] - self._prev_wins[1 - team]
            r += self.REWARD["round_win"] * d_ours
            r += self.REWARD["round_loss"] * d_theirs
            self._prev_wins = list(wins)
        # potential-based shaping (Ng et al. 1999): gamma*Phi(s') - Phi(s)
        pot = self._potential(world, seat)
        r += 0.995 * pot - self._prev_pot
        self._prev_pot = pot
        r += self.REWARD["step"]

        alive = world.players[seat]["alive"]
        self.done = bool(world.finished) or (self.terminate_on_death and not alive)
        if self.curriculum == "duel" and self.duel_enemy is not None and not world.players[self.duel_enemy]["alive"]:
            self.done = True
        if self.staged_theirs and all(not world.players[s]["alive"] for s in self.staged_theirs):
            self.done = True
        self.episode_return += r
        obs, raw = self._obs()
        info = {"decisions": self.decisions, "alive": alive, "round": world.round,
                "wins": list(world.wins), "kills": kills, "deaths": deaths,
                "damage": world.players[seat]["damage"], "raw": raw,
                "round_win": None if not world.finished else world.winner == team}
        return obs, float(r), self.done, info

    def close(self):
        self.world = None
