# AGX Racing V3.1 dry-compound pilot

This ZIP is a minimal revision of the published V3 (V11 preview controller).
Its steering, throttle, brake, ERS, aero and car design are unchanged.

## Fix

In `rsi-racing-4.4`, a race that stays dry requires two different dry tyre
compounds. The previous V3 always returned `pit_request=False`. Its dry
Parkland job `2f88117f-bd9d-45c0-a64b-0b3a41328e6b` was disqualified
after 3 laps despite 0 Python faults. All 7 officially finished competitors
made a soft-to-medium stop; the two disqualified cars did not.

V3.1 requests a soft-to-medium change from the second lap of a dry race
onward until the observation confirms a pit stop. For races observed with
wetness >= 0.5 or condition `wet`, the mandatory change remains waived.

## Validation limitations

- Python syntax and synthetic API compatibility tested.
- On exported platform observations, driving actions can be compared exactly
  to V3, but a replay does not prove the simulator will execute a pit stop.
- Submit to the platform and inspect the **new** result. Required checks:
  pit_stops >= 1, soft and medium tyre stints, `status=finished`, and no DQ.
- Pace is **not** improved in this pilot: V3's dry Parkland fastest lap was
  157.48 s vs winner 95.867 s. Speed tuning should be a separate experiment.

## Package

Upload ZIP must contain only root-level files `agent.py`, `design.json`.
No directories, no `__pycache__`, no pickle or extra dependencies.
