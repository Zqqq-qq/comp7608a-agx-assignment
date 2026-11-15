"""Hierarchical policy: BC navigation + PPO combat, switched at runtime.

Why: BC on the scripted teachers learns navigation/planting but also inherits their
0.27% fire rate, and PPO fine-tuning from that initialisation could not recover combat
(0 kills, diverging value loss). Training combat from scratch works (20/20 duels), so
keep the two skills in separate networks and switch on "is an enemy visible".
"""
import sys
from pathlib import Path

import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from policy_net import PolicyNet, act_one   # noqa: E402


def load(path):
    sd = torch.load(path, map_location="cpu", weights_only=True)
    # older checkpoints have a single value head; replicate it to the 4-head layout
    if sd.get("value.weight") is not None and sd["value.weight"].shape[0] != 4:
        n = sd["value.weight"].shape[0]
        reps = 4 // max(1, n)
        sd["value.weight"] = sd["value.weight"].repeat(min(reps, 4), 1)[:4]
        sd["value.bias"] = sd["value.bias"].repeat(min(reps, 4))[:4]
    pol = PolicyNet(obs_dim=int(sd["trunk.0.weight"].shape[1]))
    pol.load_state_dict(sd)
    pol.eval()
    return pol


class HieroPolicy:
    def __init__(self, nav_ckpt, combat_ckpt, blind_blocks=True):
        self.nav = load(nav_ckpt)
        self.combat = load(combat_ckpt)
        self.blind_blocks = blind_blocks
        self.stats = dict(nav=0, combat=0)

    def act(self, obs, raw):
        me = raw.get("me") or {}
        visible = bool(raw.get("visible"))
        if self.blind_blocks and me.get("blind_ticks"):
            visible = False
        branch = "combat" if visible else "nav"
        self.stats[branch] += 1
        pol = self.combat if branch == "combat" else self.nav
        a, _, _, _ = act_one(pol, obs, deterministic=True)
        a = self._executor(a)
        return a, branch

    @staticmethod
    def _executor(a):
        """Skill primitive: planting/defusing requires holding use while stationary.
        The BC policy presses use but keeps walking, so it never completes; the
        executor freezes movement while an objective interaction is requested."""
        if a.get("use") in ("plant", "defuse"):
            a = dict(a)
            a["move_forward"] = 0.0
            a["move_right"] = 0.0
            a["yaw_rate"] = 0.0
            a["pitch_rate"] = 0.0
            a["crouch"] = True
            a["fire"] = False
        return a
