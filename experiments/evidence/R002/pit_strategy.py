"""Dry two-compound pit fallback (reference implementation).

Rule (rsi-racing-4.4): a dry race finish requires at least two different dry
compounds. A wet race (track_wetness >= 0.5) waives it. This helper is meant to
be called from a race policy's act(); it only returns the pit request/compound,
the caller still has to merge it into the action dict.
"""


class DryCompoundPit:
    def __init__(self):
        self.used = set()
        self.done = False
        self.wet_seen = False

    def decide(self, obs):
        """Return (pit_request: bool, pit_compound: str|None)."""
        if obs.get("phase") != "race":
            return False, None

        car = obs.get("self") or {}
        weather = obs.get("weather") or {}
        wetness = float(weather.get("track_wetness", 0.0))
        if wetness >= 0.5:
            self.wet_seen = True
            return False, None
        if self.wet_seen:
            # Conservative: once the race has been wet, do not force a dry stop.
            return False, None

        compound = car.get("compound")
        if compound in ("soft", "medium", "hard"):
            self.used.add(compound)

        stops = int(car.get("pit_stops", 0) or 0)
        if stops > 0 and len(self.used) >= 2:
            self.done = True
        if self.done:
            return False, None

        # Leave enough race distance to serve the stop; lap is 0-based here.
        if int(car.get("lap", 0) or 0) >= 2 and len(self.used) < 2:
            if compound == "soft":
                return True, "medium"
            if compound == "medium":
                return True, "hard"
            return True, "medium"
        return False, None
