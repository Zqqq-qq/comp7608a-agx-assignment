#!/usr/bin/env python3
"""CLI: run, verify exports, fit effective motion envelopes, or search policy parameters."""
import argparse
import concurrent.futures
import gzip
import hashlib
import itertools
import json
import math
import statistics
import uuid
from pathlib import Path
from fpslab.maps import ROOT
from fpslab.runner import run_match


def open_log(path,binary=False):
    return gzip.open(path,'rb' if binary else 'rt') if str(path).endswith('.gz') else Path(path).open('rb' if binary else 'r')


def verify(path):
    h=hashlib.sha256();rows=0;size=0;footer=None;meta=None
    with open_log(path,True) as f:
        for raw in f:
            row=json.loads(raw)
            if row.get('type')=='metadata':meta=row
            if 'observation' in row:h.update(raw);rows+=1;size+=len(raw)
            if row.get('type')=='export_complete':footer=row
    ok=bool(footer and footer.get('complete') is True and footer.get('rows')==rows and footer.get('raw_bytes')==size and footer.get('sha256')==h.hexdigest())
    return {'passed':ok,'metadata':meta,'rows':rows,'raw_bytes':size,'sha256':h.hexdigest(),'footer':footer}


def fit_motion(path):
    groups={};previous=None;digest=hashlib.sha256();meta=None
    with open_log(path,True) as f:
        for raw in f:
            digest.update(raw);row=json.loads(raw)
            if row.get('type')=='metadata':meta=row
            if 'observation' not in row:continue
            o=row['observation'];m=o['me'];a=row.get('applied_action',row.get('action',{}))
            speed=math.hypot(m.get('vx',0),m.get('vy',0));key=o.get('map_id','unknown')
            group=groups.setdefault(key,{'speed':[],'accel':[],'decel':[]})
            eligible=o.get('phase')=='live' and m.get('alive') and m.get('grounded',True)
            if eligible and not m.get('crouch') and not a.get('walk'):group['speed'].append(speed)
            if previous and eligible:
                old,old_action,old_speed=previous;dt=(o['match_tick']-old['match_tick'])/60
                same=o['round_index']==old['round_index'] and old.get('phase')=='live' and old['me'].get('alive')
                if same and 0<dt<=.15:
                    change=(speed-old_speed)/dt;move=math.hypot(old_action.get('move_forward',0),old_action.get('move_right',0))
                    if move<.01 and old_speed>.4 and change<-.05:group['decel'].append(-change)
                    if move>.5 and change>.05 and not m.get('crouch'):group['accel'].append(change)
            previous=(o,a,speed)
    def quantiles(values):
        if not values:return {'samples':0,'p50':None,'p90':None,'p99':None}
        xs=sorted(values)
        return {'samples':len(xs),**{'p%d'%q:round(xs[min(len(xs)-1,int((len(xs)-1)*q/100))],4) for q in (50,90,99)}}
    return {'schema':'fpslab.motion-envelope.v1','source_file':Path(path).name,'file_sha256':digest.hexdigest(),
        'metadata':meta,'physics_hz_assumption':60,'groups':{k:{key:quantiles(vals) for key,vals in v.items()} for k,v in groups.items()},
        'interpretation':'Effective observed envelopes, not identified physics. Collision, weapon, posture, and input timing confound these values. No automatic engine changes.',
        'validation':verify(path)}


def search_task(task):
    cfg,params,candidate_team,folder=task
    r=run_match(cfg,['baseline','baseline'],params={str(candidate_team):params},record=False,output_root=folder)
    return {'match_id':r['id'],'params':params,'seed':cfg['seed'],'candidate_team':candidate_team,
            'score':.5 if r['winner'] is None else float(r['winner']==candidate_team),
            'round_wins':r['round_wins'],'faults':sum(p['faults'] for p in r['players']),
            'status':r['status'],'wall_seconds':r['wall_seconds']}


def search(args):
    folder=ROOT/'data'/'search'/str(uuid.uuid4());folder.mkdir(parents=True)
    candidates=[dict(stop_speed=s,aim_tolerance=a,max_wait=w) for s,a,w in
                itertools.product((.1,.5),(.03,.06),(.15,.45))]
    tasks=[({'map':args.map,'preset':'quick','seed':args.seed+i},params,side,str(folder/'runs'))
           for params in candidates for i in range(args.seeds) for side in (0,1)]
    with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows=list(pool.map(search_task,tasks))
    ranked=[]
    for params in candidates:
        selected=[r for r in rows if r['params']==params]
        valid=[r for r in selected if r['status']=='completed' and not r['faults']]
        ranked.append({'params':params,'valid_matches':len(valid),'total_matches':len(selected),
                       'mean_score':sum(r['score'] for r in valid)/len(valid) if valid else None})
    ranked.sort(key=lambda r:-(r['mean_score'] if r['mean_score'] is not None else -1))
    report={'kind':'local-parameter-grid','approximation':True,'map':args.map,'seed_start':args.seed,
        'seeds_per_candidate':args.seeds,'paired_sides':True,'ranking':ranked,'matches':rows,
        'warning':'Training/search seeds only. Re-evaluate on held-out seeds and maps, then on AGX; this is not a trained model or official win rate.'}
    (folder/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({'results':str(folder/'results.json'),'best_training_candidate':ranked[0],'matches':len(rows)},ensure_ascii=False,indent=2))


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    r=sub.add_parser('run');r.add_argument('--map',default='arena');r.add_argument('--seed',type=int,default=42)
    r.add_argument('--preset',choices=['quick','standard'],default='quick');r.add_argument('--team0',default='baseline');r.add_argument('--team1',default='cautious')
    g=sub.add_parser('geometry');g.add_argument('--map',default='mirage');g.add_argument('--require-assets',action='store_true')
    v=sub.add_parser('verify');v.add_argument('log',type=Path)
    c=sub.add_parser('calibrate');c.add_argument('log',type=Path);c.add_argument('--output',type=Path,required=True)
    c=sub.add_parser('audit-combat');c.add_argument('events',type=Path);c.add_argument('frames',type=Path);c.add_argument('--output',type=Path,required=True)
    a=sub.add_parser('audit');a.add_argument('log',type=Path);a.add_argument('--output',type=Path,required=True)
    s=sub.add_parser('search');s.add_argument('--map',default='arena');s.add_argument('--seed',type=int,default=1000)
    s.add_argument('--seeds',type=int,default=2);s.add_argument('--workers',type=int,default=2)
    args=p.parse_args()
    if args.command=='run':print(json.dumps(run_match({'map':args.map,'seed':args.seed,'preset':args.preset},[args.team0,args.team1]),ensure_ascii=False,indent=2))
    elif args.command=='geometry':
        from fpslab.maps import Map
        game_map=Map(args.map);print(json.dumps(game_map.geometry_status,ensure_ascii=False,indent=2))
        if args.require_assets and game_map.geometry_status['kind']!='hash-verified-triangle-assets':raise SystemExit(1)
    elif args.command=='verify':
        result=verify(args.log);print(json.dumps(result,ensure_ascii=False,indent=2))
        if not result['passed']:raise SystemExit(1)
    elif args.command=='audit-combat':
        from fpslab.calibration import audit_combat
        result=audit_combat(args.events,args.frames);args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(args.output)
    elif args.command=='audit':
        from fpslab.calibration import audit
        result=audit(args.log);args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(args.output)
        if not result['integrity']['passed']:raise SystemExit(1)
    elif args.command=='calibrate':
        result=fit_motion(args.log);args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2));print(args.output)
    else:
        if not 1<=args.seeds<=20 or not 1<=args.workers<=8:p.error('seeds 1–20, workers 1–8')
        search(args)


if __name__=='__main__':main()
