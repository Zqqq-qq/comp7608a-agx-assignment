"""Teammate-aware rules (phase A).

Only legal observation fields are used:
  teammates[i] = {seat, alive, cash, equipment, zone}

Three rules, each independently switchable so we can ablate them:
  R1 hold_when_supported  : a teammate is alive, has a rifle, and shares our zone
                            -> do not push alone; hold the current angle
  R2 retreat_when_alone   : no alive teammate -> stop advancing, back toward our site
                            side and keep the current facing (do not hunt)
  R3 lead_when_armed      : we hold a rifle while alive teammates only have pistols
                            -> advance (we are the one who can trade)

The module returns a *mode* rather than an action:
    "advance" | "hold" | "retreat"
so the caller (hierarchical policy) decides how to move/shoot.
"""
from __future__ import annotations

RIFLES = {"m4a1", "ak47", "awp", "aug", "sg553", "m4a1_silencer", "famas", "galil",
          "mp9", "mp7", "mac10", "ump45", "p90", "bizon"}


def _weapons(entry) -> set:
    eq = entry.get("equipment") or []
    if isinstance(eq, dict):
        eq = [v for v in eq.values() if v]
    return {str(x) for x in eq if x}


def _has_rifle(entry) -> bool:
    return bool(_weapons(entry) & RIFLES)


def teammate_mode(raw: dict, rules=("R1", "R2", "R3")) -> dict:
    """Return {mode, reason, alive_teammates, armed_teammates}."""
    me = raw.get("me") or {}
    mates = raw.get("teammates") or []
    alive = [m for m in mates if m.get("alive")]
    armed = [m for m in alive if _has_rifle(m)]
    my_rifle = _has_rifle({"equipment": me.get("equipment") or me.get("slots") or []})

    my_zone = None
    for m in mates:                      # zones are the only positional signal
        if m.get("seat") == me.get("seat"):
            my_zone = m.get("zone")
            break
    supported = any(m.get("zone") and m.get("zone") == my_zone for m in armed)

    mode, reason = "advance", "default"
    if "R2" in rules and not alive:
        mode, reason = "retreat", "alone"
    elif "R1" in rules and supported and not my_rifle:
        mode, reason = "hold", "supported_by_rifle_teammate"
    elif "R3" in rules and my_rifle and alive and not armed:
        mode, reason = "advance", "we_are_the_only_rifle"
    return dict(mode=mode, reason=reason, alive_teammates=len(alive), armed_teammates=len(armed))
