import json
from v5_site_training import GpuSim, OUT, V32, source, rollout
from torch.utils import cpp_extension
cpp_extension.SUBPROCESS_DECODE_ARGS=("utf-8","backslashreplace")
sim=GpuSim("nevaio-r3-v54",E=2,device="cuda",audio=True)
assert sim.graph_mode=="decision" and sim.grenades is not None
candidate=(OUT/"nevaio-zone-cover-candidate.py").read_text(encoding="utf-8")
with (OUT/"zone-cover-full-1123.jsonl").open("x",encoding="utf-8") as stream:
 for seed in (6401,6402):
  for label,text in (("baseline",source(V32)),("candidate",candidate)):
   result=rollout(sim,text,seed,60000,label,mixed=True)
   stream.write(json.dumps(result)+"\n");stream.flush()
   print(result,flush=True)
   assert all(result["finished"])
