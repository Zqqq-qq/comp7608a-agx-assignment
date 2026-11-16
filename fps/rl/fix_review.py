"""Fix the P1 issues Zqqq raised on PR #36/#38.

1) actor features must not read hidden world state (bomb position from world)
2) bc_platform label order must match the policy layout
3) profile_players must only count rounds for players actually in that match
"""
from pathlib import Path
import ast
import re

HERE = Path(__file__).resolve().parent

# ---------------------------------------------------------------- fps_env.py
p = HERE / "fps_env.py"
src = p.read_text(encoding="utf-8")

helper = '''    def _goal_from_obs(self, raw):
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

'''
anchor = "    def _objective(self, world, seat):"
assert anchor in src
src = src.replace(anchor, helper + anchor, 1)

src = src.replace(
    '''        me = raw["me"]
        goal = self._objective(self.world, self.learner_seat)''',
    '''        me = raw["me"]
        goal = self._goal_from_obs(raw)''')
src = src.replace(
    '''        base = np.asarray(fps_features.encode(raw), dtype=np.float32)
        me = raw["me"]
        goal = self._objective(self.world, seat)''',
    '''        base = np.asarray(fps_features.encode(raw), dtype=np.float32)
        me = raw["me"]
        goal = self._goal_from_obs(raw)''')
p.write_text(src, encoding="utf-8")
ast.parse(src)
print("fps_env: actor goal now derived from legal observation")

# ---------------------------------------------------------------- bc_platform.py
q = HERE / "bc_platform.py"
t = q.read_text(encoding="utf-8")
old = '''                use = USE_MAP.get(str(aa.get("use", "none")), 0)
                Y.append([float(np.clip(aa.get("yaw_rate") or 0.0, -1, 1)),
                          float(np.clip(aa.get("pitch_rate") or 0.0, -1, 1)),
                          float(np.clip(aa.get("move_forward") or 0.0, -1, 1)),
                          float(np.clip(aa.get("move_right") or 0.0, -1, 1)),
                          float(bool(aa.get("fire"))), float(bool(aa.get("crouch"))), float(bool(aa.get("jump"))),
                          float(use), float(int(aa.get("weapon_slot", 1) or 0))])'''
new = '''                # single source of truth for the action layout: fps_features.label
                cont, flags, use_idx, slot_idx = fps_features.label(aa)
                Y.append([cont[0], cont[1], cont[2], cont[3],
                          flags[0], flags[1], flags[2],
                          float(use_idx), float(slot_idx)])'''
assert old in t, "bc label block not found"
t = t.replace(old, new, 1)
q.write_text(t, encoding="utf-8")
ast.parse(t)
print("bc_platform: labels now use fps_features.label (forward,right,yaw,pitch / fire,crouch,reload)")

# ---------------------------------------------------------------- profile_players.mjs
r = Path(HERE.parent / "top_players2.mjs")
if not r.exists():
    r = Path(HERE.parent.parent / ".agx-tools" / "top_players2.mjs")
js = r.read_text(encoding="utf-8")
old_js = "  for (const s of stats.values()) s.rounds += rounds;"
new_js = "  // only players who actually appear in THIS match get the rounds counted\n  for (const [name, s] of stats.entries()) if (s.matches.has(mid)) s.rounds += rounds;"
assert old_js in js, "rounds accumulation not found"
js = js.replace(old_js, new_js, 1)
r.write_text(js, encoding="utf-8")
print("profile_players: rounds counted only for match participants")
