"""Platform 9-field action <-> gpusim 6-field + pit adapter.

Platform action keys:
  throttle, brake, steer, ers_mode, aero_mode, override, aid,
  pit_request, pit_compound

gpusim action keys:
  throttle, brake, steer, ers_mode, aero_mode, override
plus a separate pit request/compound pair.

The mapping is intentionally explicit so tests can prove round-trip
semantics. Platform `aid` is represented as `override` in gpusim because
the reference model has one override channel.
"""
from typing import Dict, Optional, Tuple


PLATFORM_KEYS = (
    "throttle", "brake", "steer", "ers_mode", "aero_mode",
    "override", "aid", "pit_request", "pit_compound",
)
SIM_KEYS = ("throttle", "brake", "steer", "ers_mode", "aero_mode", "override")


def _clip(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


def platform_to_sim(action: Dict) -> Tuple[Dict, bool, Optional[str]]:
    """Return (6-field sim action, pit_request, pit_compound)."""
    if not isinstance(action, dict):
        raise TypeError("action must be a dict")
    sim = {
        "throttle": _clip(action.get("throttle", 0.0), 0.0, 1.0),
        "brake": _clip(action.get("brake", 0.0), 0.0, 1.0),
        "steer": _clip(action.get("steer", 0.0), -1.0, 1.0),
        "ers_mode": int(action.get("ers_mode", 1)),
        "aero_mode": int(action.get("aero_mode", 0)),
        "override": bool(action.get("override", False) or action.get("aid", False)),
    }
    if sim["ers_mode"] not in (0, 1, 2, 3):
        raise ValueError("ers_mode must be 0..3")
    if sim["aero_mode"] not in (0, 1):
        raise ValueError("aero_mode must be 0 or 1")
    pit = bool(action.get("pit_request", False))
    compound = action.get("pit_compound")
    if compound is not None and compound not in ("soft", "medium", "hard"):
        raise ValueError("invalid pit_compound")
    return sim, pit, compound


def sim_to_platform(sim_action: Dict, pit_request: bool = False,
                    pit_compound: Optional[str] = None) -> Dict:
    """Return a legal 9-field platform action dict."""
    if not isinstance(sim_action, dict):
        raise TypeError("sim_action must be a dict")
    return {
        "throttle": _clip(sim_action.get("throttle", 0.0), 0.0, 1.0),
        "brake": _clip(sim_action.get("brake", 0.0), 0.0, 1.0),
        "steer": _clip(sim_action.get("steer", 0.0), -1.0, 1.0),
        "ers_mode": int(sim_action.get("ers_mode", 1)),
        "aero_mode": int(sim_action.get("aero_mode", 0)),
        "override": bool(sim_action.get("override", False)),
        "aid": bool(sim_action.get("override", False)),
        "pit_request": bool(pit_request),
        "pit_compound": pit_compound,
    }
