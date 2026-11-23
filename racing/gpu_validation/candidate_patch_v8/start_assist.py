"""Highland start-line steering assist (reference implementation).

The 2026-11-15 replay showed all three highland qualifying runs going off at
s~6591 (the start/finish kink, radius ~16.4 m, half width 6.39 m). Adding a
-0.2 steer bias for the first ~15 decisions (or while s is in the start/finish
window) kept all three replays inside the track in the CPU reference model.
This is a candidate control fix; it still needs platform validation.
"""


def _clip(value, low, high):
    return max(low, min(high, value))


class HighlandStartAssist:
    def __init__(self, offset=-0.2, s_high=6500.0, s_low=80.0):
        self.offset = offset
        self.s_high = s_high
        self.s_low = s_low

    def apply(self, track_id, phase, lap, s, steer):
        """Return the (possibly assisted) normalized steer command."""
        if track_id != "highland":
            return steer
        if phase not in ("qualifying", "race"):
            return steer
        if int(lap) != 0:
            return steer
        if s >= self.s_high or s <= self.s_low:
            return _clip(steer + self.offset, -1.0, 1.0)
        return steer
