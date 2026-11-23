# 8fc / 0bd exact initial states

`8fc_parkland_seat1.json` is a **single exported state** from the 8fc platform
frame (tick 84053, t=1400.8833). `0bd_parkland_seat4.json` is the separate
0bd winner state (seat 4, wet 0.346639). Neither is a raw frame dump and
neither contains other cars' data.

**Setup matching matters:** the 8fc winner seat1 uses ballast 40 / fuel 12;
the frozen v8 setup is ballast 20 / fuel 9 and matches 8fc **seat5** (our
car). `8fc_parkland_seat5.json` is the exact seat5 state (s=5778.930,
n=-3.500, fuel 9) for testing the frozen v8 setup. Do not call a seat1
state + v8 design an exact v8 replay; it mixes winner setup/state with the
v8 design.

Use it when you need the exact 8fc start instead of `official start grid P1`.
The state is from the platform car (fuel 12.0 kg, soft tyres); the frozen v8
design is separate. To compare v8 vs BC, feed the same state to both.

```python
import json
import numpy as np
import model as MD
from track import Track
from race import RaceSim

j = json.load(open("initial_states/8fc_parkland_seat1.json"))
T = Track("parkland")
design = json.load(open("candidate_patch_v8/design.json"))["design"]
sim = RaceSim(1, 1, design, T, 4, "f32")
car = sim.base_cars[0]
st = MD.new_state(car, j["state"]["x"], j["state"]["y"], j["state"]["yaw"],
                  j["state"]["speed_mps"], fuel=j["state"]["fuel_kg"],
                  soc=j["state"]["ers_soc_mj"], gear=j["state"]["gear"],
                  t_surf=j["state"]["tyre_temp_c"][0])
st.vx = j["state"]["vx"]; st.vy = j["state"]["vy"]
st.r = j["state"]["yaw_rate"]; st.delta = j["state"]["delta"]
st.ts = np.array(j["state"]["tyre_temp_c"], float)
st.tc = st.ts - 6.3
st.wear = np.array(j["state"]["tyre_wear"], float)
st.disc = np.array(j["state"]["brake_temp_c"], float)
st.rh = np.array(j["state"]["ride_height_mm"], float) / 1000.0
st.rhv = np.zeros(2); st.alpha = np.zeros(4)
st.s = j["state"]["s"]; st.n = j["state"]["n"]; st.i_trk = j["state"]["i_trk"]
sim.set_state(0, st, j["env"])
sim.rq["status"][0][0] = 1
sim.rq["pit_cmp"][0][0] = -1
sim.rq["dist"][0][0] = j["state"]["dist"]
sim.upload(); sim.push_race(); sim.snapshot()
```

Notes:

- `j["env"]` is `{wet: 0.765167, air: 24.0, trk_t: 23.8787}`.
- `j["state"]["n"]` is -3.500 (P1 grid), not 0; use it as-is.
- The 8fc match finished; this state is safe to use as the exact initial
  condition for the A/B.
