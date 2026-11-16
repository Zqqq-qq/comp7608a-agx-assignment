"""Teacher-forced legal-observation replay, NOT counterfactual engine rollout.

Historical observations remain fixed when actions change; no candidate win rate
or damage can be inferred. Private data are never copied into the repository.
"""
import collections
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
ARCHIVE=Path(sys.argv[1])
OUT=Path(sys.argv[2])
CANDIDATE=ROOT/(sys.argv[3] if len(sys.argv)>3 else 'fps/candidates/v3.3')
spec=importlib.util.spec_from_file_location('candidate',CANDIDATE/'agent.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
BASE='79541cbda794b2c135486cbe6a21d0d21911ea133ff218f9993bf9702abff4fa'
VARIANTS=['v2','v33']+['without_'+k for k in mod.CONFIG]
NUMERIC={'move_forward','move_right','yaw_rate','pitch_rate','climb'}
BOOL={'jump','crouch','duck','walk','fire','fire_secondary','reload','sprint','ads'}
def validate(a):
    assert isinstance(a,dict)
    for k,x in a.items():
        if k in NUMERIC:assert type(x) in (int,float) and math.isfinite(x) and -1<=x<=1
        elif k in BOOL:assert type(x) is bool
        elif k=='weapon_slot':assert type(x) is int and x in (0,1,2)
        elif k=='buy':assert x in ('ak47','m4a1','defusekit','armor')
        elif k=='use':assert x in ('plant','defuse','pickup')
        elif k=='pickup_id':assert x is None or isinstance(x,str) and 0<len(x)<=128
        else:raise AssertionError('Unexpected action key '+k)
def same(a,b):
    return a.keys()==b.keys() and all((abs(x-b[k])<1e-7 if type(x) is float and type(b[k]) in (int,float) else x==b[k]) for k,x in a.items())
manifest=json.loads((ARCHIVE/'manifest.json').read_text());matches=[];wall=time.time()
for match in manifest['matches']:
    if match['voided'] or match['zip_sha256']!=BASE:continue
    path=ARCHIVE/next(f['path'] for f in match['files'] if f['kind']=='training')
    players={v:mod.BaselineV2() if v=='v2' else mod.Player() for v in VARIANTS}
    counts={v:collections.Counter() for v in VARIANTS};timing={v:[] for v in VARIANTS}
    errors=[];mismatch=0;steps=0
    with path.open() as stream:
        for line in stream:
            row=json.loads(line)
            if 'observation' not in row:continue
            o=row['observation'];steps+=1
            for variant,p in players.items():
                for k in mod.CONFIG:mod.CONFIG[k]=(variant!='without_'+k)
                start=time.process_time_ns()
                try:
                    a=p.act(o)
                    ns=time.process_time_ns()-start
                    counts[variant]['strategy_cpu_ns']+=ns
                    counts[variant]['max_call_ns']=max(counts[variant]['max_call_ns'],ns)
                    if steps%40==0:timing[variant].append(ns)
                    validate(a);counts[variant]['valid_actions']+=1
                    if variant=='v2' and not same(a,row['action']):mismatch+=1
                    if o['phase']=='live' and o['me']['alive']:
                        counts[variant]['live_alive']+=1
                        counts[variant]['requested_fire']+=bool(a.get('fire'))
                        counts[variant]['requested_reload']+=bool(a.get('reload'))
                        counts[variant]['requested_plant']+=a.get('use')=='plant'
                        counts[variant]['requested_defuse']+=a.get('use')=='defuse'
                        counts[variant]['move_requested']+=abs(a.get('move_forward',0))+abs(a.get('move_right',0))>0.1
                except Exception as e:
                    counts[variant]['errors']+=1
                    if len(errors)<20:errors.append({'variant':variant,'step':row['step'],'error':repr(e)})
    for variant,values in timing.items():
        values.sort()
        if values:counts[variant]['sampled_p99_ns']=values[min(len(values)-1,int(len(values)*.99))]
    result={'match_id':match['match_id'],'training_sha256':next(f['sha256'] for f in match['files'] if f['kind']=='training'),'map':match['map'],'decisions':steps,'v2_recorded_action_mismatches':mismatch,'variants':{v:dict(c) for v,c in counts.items()},'errors':errors}
    matches.append(result)
    OUT.write_text(json.dumps({'scope':'Fixed historical legal inputs; strategy execution/contract checks only, no engine state changes or win estimates','candidate_directory':str(CANDIDATE.relative_to(ROOT)),'source_zip_sha256':BASE,'candidate_source_sha256':hashlib.sha256((CANDIDATE/'agent.py').read_bytes()).hexdigest(),'matches':matches,'complete':False},ensure_ascii=False,indent=2))
    print(match['match_id'][:8],steps,'v2_mismatch',mismatch,'errors',sum(c.get('errors',0) for c in counts.values()),'v33_cpu_s',round(counts['v33']['strategy_cpu_ns']/1e9,4),flush=True)
data=json.loads(OUT.read_text());data.update(complete=True,wall_s=time.time()-wall,variants=VARIANTS);OUT.write_text(json.dumps(data,ensure_ascii=False,indent=2))
