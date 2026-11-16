"""Mixed teacher: hand-written navigation/objective policy + a learned combat net.

Why: `official-v2` walks, buys, plants and defuses correctly but its combat is weak;
our duel checkpoint wins 6-10 m duels but never learned to walk. Distilling a *single*
network from the two teachers gives one policy with both behaviours.

Design notes:
  * the combat branch needs the 65-dim feature vector, which the collector already
    computes once per seat per step; passing it in avoids updating the per-seat memory
    twice (that would desynchronise train-time and run-time encoding).
  * the switch uses a hysteresis band so behaviour does not flicker at the boundary:
    enter combat at `enter_range`, leave only above `exit_range`.
"""
from __future__ import annotations

import math


def nearest_visible(obs):
    """(distance, enemy dict) of the nearest visible enemy, or (None, None)."""
    me = obs.get("me") or {}
    if not me.get("alive") or me.get("blind_ticks"):
        return None, None
    vis = obs.get("visible") or []
    if not vis:
        return None, None
    e = min(vis, key=lambda v: (v.get("x", 0) - me.get("x", 0)) ** 2
            + (v.get("y", 0) - me.get("y", 0)) ** 2)
    return math.hypot(e.get("x", 0) - me.get("x", 0), e.get("y", 0) - me.get("y", 0)), e


def should_fight(obs, enter_range=10.0, exit_range=14.0, was_fighting=False):
    """Hysteresis decision: start fighting under `enter_range`, keep fighting until
    the enemy is beyond `exit_range` (or disappears)."""
    dist, _ = nearest_visible(obs)
    if dist is None:
        return False
    return dist <= (exit_range if was_fighting else enter_range)


class MixedTeacher:
    """`nav` is any object with `.act(obs)`; `combat` returns an action dict from a
    65-dim feature vector."""

    def __init__(self, nav, combat_fn, enter_range=10.0, exit_range=14.0):
        self.nav = nav
        self.combat_fn = combat_fn
        self.enter_range = enter_range
        self.exit_range = exit_range
        self.fighting = False
        self.stats = {"nav": 0, "combat": 0}

    def act_with_feat(self, obs, feat):
        self.fighting = should_fight(obs, self.enter_range, self.exit_range, self.fighting)
        if self.fighting:
            self.stats["combat"] += 1
            return self.combat_fn(feat)
        self.stats["nav"] += 1
        return self.nav.act(obs)

    def act(self, obs):
        # fallback for callers that do not pre-compute features
        return self.nav.act(obs)
