import hashlib
import json
from torch.utils import cpp_extension

from nevaio_early_a import run, E, ROUNDS, MAP
from v5_site_training import GpuSim, OUT, V32, source


def variant(base):
    marker="        goal=list(site['center'])"
    assert base.count(marker)==1
    return base.replace(marker,"""        if (o.get('map_id') == 'nevaio-r3-v54' and o['side'] == 'defend'
                and bomb['state'] != 'planted' and not o['visible']
                and (not self.memory or tick-self.memory[1] > PARAMS['memory_ticks'])):
            cover_context=(o['round_index'],o['side'])
            if (getattr(self,'_coverage_context',None) != cover_context
                    or tick >= getattr(self,'_coverage_next',0)):
                self._coverage_context=cover_context
                self._coverage_next=tick+120
                self._coverage_checks=getattr(self,'_coverage_checks',0)+1
                counts={s['id']:0 for s in self.sites}
                for ally in o.get('teammates',[]):
                    if ally.get('alive') and ally.get('zone') in counts:
                        counts[ally['zone']]+=1
                low=min(counts,key=counts.get)
                self._coverage_site=(low if max(counts.values())-counts[low] >= 2 else None)
                if self._coverage_site is not None:
                    self._coverage_changes=getattr(self,'_coverage_changes',0)+1
            chosen=getattr(self,'_coverage_site',None)
            if chosen:
                site=next(s for s in self.sites if s['id']==chosen)
""" + marker)


def main():
    cpp_extension.SUBPROCESS_DECODE_ARGS=("utf-8","backslashreplace")
    base=source(V32)
    candidate=variant(base)
    with (OUT/"nevaio-zone-cover-candidate.py").open("x",encoding="utf-8") as stream:
        stream.write(candidate)
    sim=GpuSim(MAP,E=E,device="cuda",audio=True)
    assert sim.graph_mode=="decision" and sim.grenades is not None
    with (OUT/"nevaio-zone-cover-6201-6302.jsonl").open("x",encoding="utf-8") as stream:
        for force_b,seeds in ((False,(6201,6202)),(True,(6301,6302))):
            for seed in seeds:
                for label,text in (("baseline",base),("zone_cover",candidate)):
                    result=run(sim,text,seed,label,force_b)
                    result["force_b"]=force_b
                    stream.write(json.dumps(result)+"\n")
                    stream.flush()
                    print(force_b,seed,label,result["completed"],sum(r["won"] for r in result["rounds"]),flush=True)
                    assert result["completed"]==[ROUNDS]*E


if __name__=="__main__":
    main()
