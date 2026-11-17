"""Replay recorded legal inputs, not new trajectories, rewards, or win rates."""
import argparse
import collections
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import time

ROOT=Path(__file__).resolve().parents[2]
BASE_SHA='5c094e8aeeff1a0d94fad448b9296b82d6fe4646de821cb7a0eaadd407d250ad'
ap=argparse.ArgumentParser();ap.add_argument('--archive',required=True);ap.add_argument('--out',required=True);args=ap.parse_args()
archive=Path(args.archive);manifest=json.loads((archive/'manifest.json').read_text())
base=archive/'versions/V3.2/agent.py';assert hashlib.sha256(base.read_bytes()).hexdigest()==BASE_SHA
source=ROOT/'fps/candidates/v3.3-171630/agent.py'
def module(path,name,flags):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    m.CONFIG.update(flags);return m
modules={
 'v32':module(base,'old',{}),
 'v33':module(source,'new',{}),
 'site_only':module(source,'site',{'reactive_mobility':False}),
 'mobility_only':module(source,'mobility',{'site_opportunities':False}),
 'both_off':module(source,'off',{'reactive_mobility':False,'site_opportunities':False})}
allowed={'weapon_slot','move_forward','move_right','yaw_rate','pitch_rate','crouch','fire','reload','jump','walk','sprint','use','buy','message','drop','throw','pickup','lean','ads'}
results=[];begin=time.perf_counter()
def equivalent(a,b):
    if isinstance(a,dict) and isinstance(b,dict):
        return a.keys()==b.keys() and all(equivalent(a[k],b[k]) for k in a)
    if type(a) is bool or type(b) is bool:return type(a) is type(b) and a==b
    if isinstance(a,(int,float)) and isinstance(b,(int,float)):
        return math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-9)
    return a==b

for item in manifest['matches']:
    t=item['training']
    if not t:continue
    assert t['source_hash']=='743ccdc4f1b15280dae899d4e5af64b893100e321d65fcd63303ed6ad6f1ebbf'
    path=archive/t['path'];assert hashlib.sha256(path.read_bytes()).hexdigest()==t['sha256']
    players={k:m.Player() for k,m in modules.items()};counts={k:collections.Counter() for k in modules};rows=0;old_exact=0;old_tolerant=0;legacy_exact=0;timings=[]
    for line in path.open():
        row=json.loads(line);o=row.get('observation')
        if not o:continue
        rows+=1;actions={}
        # Never pass metadata, seed, applied_action, reward, or public replay.
        for name,p in players.items():
            started=time.perf_counter();action=p.act(o)
            if name=='v33':timings.append(time.perf_counter()-started)
            assert isinstance(action,dict) and set(action)<=allowed,(name,action)
            json.dumps(action,allow_nan=False)
            for k in ('move_forward','move_right','yaw_rate','pitch_rate'):
                if k in action:assert -1<=action[k]<=1,(k,action[k])
            c=counts[name];c['callbacks']+=1;c['fire_requests']+=bool(action.get('fire'));c['plant_requests']+=action.get('use')=='plant';c['defuse_requests']+=action.get('use')=='defuse'
            if action.get('fire'):c['fire_with_movement_request']+=abs(action.get('move_forward',0))+abs(action.get('move_right',0))>.1
            actions[name]=action
        old_exact+=actions['v32']==row['action'];old_tolerant+=equivalent(actions['v32'],row['action']);legacy_exact+=actions['v32']==actions['both_off']
        counts['v33']['different_from_v32']+=actions['v33']!=actions['v32']
    assert legacy_exact==rows,('legacy mismatch',item['match_id'],legacy_exact,rows)
    assert old_tolerant==rows,('recorded baseline semantic mismatch',item['match_id'],old_tolerant,rows)
    timings.sort();result=dict(match_id=item['match_id'],log_sha256=t['sha256'],rows=rows,recorded_v32_exact=old_exact,recorded_v32_tolerance_1e_9=old_tolerant,both_flags_off_exact=legacy_exact,counts={k:dict(v) for k,v in counts.items()},v33_act_local_p99_ms=timings[int(len(timings)*.99)]*1000,v33_act_local_max_ms=max(timings)*1000)
    results.append(result);print(item['match_id'][:8],rows,dict(counts['v33']),flush=True)
out=dict(scope='Recorded legal input replay only; trajectories belong to V3.2, not counterfactual matches, held-out evaluation, engine validation or AGX admission.',candidate_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),baseline_sha256=BASE_SHA,rows=sum(r['rows'] for r in results),variants=list(modules),wall_seconds=time.perf_counter()-begin,matches=results)
Path(args.out).write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
