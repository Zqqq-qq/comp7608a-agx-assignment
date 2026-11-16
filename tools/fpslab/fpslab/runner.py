"""Reproducible local matches and per-seat observation/action evidence."""
import dataclasses
import gzip
import hashlib
import json
import re
import time
import uuid
import zipfile
from pathlib import Path
from .engine import Config, World, RULES_VERSION
from .maps import ROOT, Map
from .policies import Policy, BUILTINS
from .runtime import PythonPolicy
from .combat import PUBLIC_CATALOG_BYTES
from .utilities import PROFILE_BYTES

# Preserve the implementation loaded by this process, even if files are edited later.
SOURCE_CONTENT={p.relative_to(ROOT).as_posix():p.read_bytes() for p in (ROOT/'fpslab').glob('*.py')}
SOURCE_CONTENT['data/reference/catalog.json']=PUBLIC_CATALOG_BYTES
SOURCE_CONTENT['data/reference/utility-profile.json']=PROFILE_BYTES
SOURCE_HASHES={name:hashlib.sha256(data).hexdigest() for name,data in SOURCE_CONTENT.items()}
assert 'fpslab/policies.py' in SOURCE_HASHES, 'SOURCE_HASHES keys must be posix-style'


def wire(row):return json.dumps(row,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()+b'\n'


class TrainingWriter:
    def __init__(self,path,meta):
        self.stream=gzip.open(path,'wb',compresslevel=1);self.hash=hashlib.sha256();self.rows=0;self.size=0
        self.stream.write(wire(dict(type='metadata',schema='fpslab.training-export.v1',complete=False,
                                   completion_record='export_complete',observation_semantics='actual_local_policy_input',**meta)))

    def add(self,row):
        b=wire(row);self.stream.write(b);self.hash.update(b);self.size+=len(b);self.rows+=1

    def close(self,outcome,complete=True):
        self.stream.write(wire(dict(type='outcome',**outcome)))
        self.stream.write(wire(dict(type='export_complete',complete=complete,rows=self.rows,raw_bytes=self.size,sha256=self.hash.hexdigest())))
        self.stream.close()


def resolve_agent(name):
    if name in BUILTINS:return None
    if name=='official-v2':return ROOT/'agents'/'official_v2.py'
    if name=='peer-how-v31':return ROOT/'agents'/'peer_how_v31.py'
    if re.fullmatch(r'local-[a-f0-9]{16}',name):
        path=ROOT/'data'/'agents'/(name+'.py')
        if path.exists():return path
    raise ValueError('Unknown agent: '+name)


def run_match(config=None, team_agents=('baseline','cautious'), params=None, output_root=None,
              match_id=None, record=True, progress=None, cancelled=None):
    cfg=Config.from_dict(config);game_map=Map(cfg.map);world=World(cfg,game_map)
    source_content=dict(SOURCE_CONTENT,**game_map.geometry_source_files)
    source_hashes={name:hashlib.sha256(data).hexdigest() for name,data in source_content.items()}
    mid=match_id or str(uuid.uuid4());out=Path(output_root or ROOT/'data'/'matches')/mid
    out.mkdir(parents=True,exist_ok=True)
    agent_paths=[resolve_agent(x) for x in team_agents]
    identities=[];policies=[];training=[];start=time.perf_counter();cancel=False
    framefile=None
    try:
        with zipfile.ZipFile(out/'source-snapshot.zip','w',zipfile.ZIP_DEFLATED) as z:
            for name,data in source_content.items():z.writestr(name,data)
        frozen_agents={}
        for team,path in enumerate(agent_paths):
            if path:
                frozen=out/('agent-team%d.py'%team);frozen.write_bytes(path.read_bytes());frozen_agents[team]=frozen
        for seat in range(10):
            team=seat//5;name=team_agents[team];path=agent_paths[team]
            if path:
                frozen=frozen_agents[team]
                policy=PythonPolicy(frozen,seat,cfg.seed,out/('stderr-%d.log'%seat))
                identity={'id':name,'sha256':hashlib.sha256(frozen.read_bytes()).hexdigest(),'source_kind':'trusted-python'}
            else:
                policy=Policy(game_map,name,(params or {}).get(str(team),{}))
                identity={'id':name,'params':policy.params,'source_kind':'bundled-rule-policy',
                          'sha256':SOURCE_HASHES['fpslab/policies.py']}
            policies.append(policy);identities.append(identity)
            if record:training.append(TrainingWriter(out/('training-seat%d.jsonl.gz'%seat),
                       {'job_id':mid,'seed':cfg.seed,'seat':seat,'team':team,'agent':identity,'rules_version':RULES_VERSION}))
        (out/'manifest.json').write_text(json.dumps({'id':mid,'origin':'fpslab-local','approximation':True,'config':dataclasses.asdict(cfg),
            'agents':identities,'engine_version':RULES_VERSION,'map_id':game_map.id,'map_hash':game_map.hash,'physics_geometry':game_map.geometry_status,
            'source_hashes':source_hashes,'source_snapshot':'source-snapshot.zip',
            'recorded_seats':list(range(10)) if record else []},ensure_ascii=False,indent=2), encoding='utf-8')
        if record:
            (out/'public-static.json').write_text(json.dumps({'type':'map','map':game_map.public(),
                'physics_hz':60,'action_hz':20,'frame_hz':10,'approximation':True},ensure_ascii=False), encoding='utf-8')
            framefile=gzip.open(out/'public-frames.jsonl.gz','wb',compresslevel=1)
            framefile.write(wire(world.frame()))
        decisions=0;max_decisions=300000
        while not world.finished and decisions<max_decisions:
            if cancelled and cancelled():cancel=True;break
            # Freeze all ten views before invoking any policy or advancing the world.
            observations=[world.observe(i,first=decisions==0) for i in range(10)]
            actions=[];faults=[];before=[p['faults'] for p in world.players]
            for seat,(policy,obs) in enumerate(zip(policies,observations)):
                try:action=policy.act(obs);fault=False
                except Exception as exc:
                    action={};fault=True;world.players[seat]['faults']+=1
                    world.emit('fault',seat=seat,error=type(exc).__name__+': '+str(exc)[:200])
                    if isinstance(policy,PythonPolicy):policy.close()
                    # A failed process is replaced by a neutral policy without endless retries.
                    policies[seat]=IdlePolicy()
                actions.append(action);faults.append(fault)
            world.step(actions)
            if record:
                for seat in range(10):training[seat].add({'seat':seat,'step':observations[seat]['match_tick'],
                    'observation':observations[seat],'action':actions[seat],'applied_action':world.last_actions[seat],
                    'fault':faults[seat] or world.players[seat]['faults']>before[seat]})
                if decisions%2==0:framefile.write(wire(world.frame()))
            decisions+=1
            if progress and decisions%100==0:progress({'decisions':decisions,'sim_seconds':round(world.tick/60,1),
                'round':world.round+1,'round_wins':world.wins.copy(),'wall_seconds':round(time.perf_counter()-start,2)})
        complete=world.finished and not cancel
        outcome={'winner':world.winner,'round_wins':world.wins,'completed':complete,'cancelled':cancel}
        for writer in training:writer.close(outcome,complete)
        training=[]
        if framefile:framefile.write(wire(world.frame()));framefile.close();framefile=None
        (out/'public-events.jsonl').write_bytes(b''.join(wire(e) for e in world.events))
        elapsed=time.perf_counter()-start
        result={'id':mid,'origin':'fpslab-local','approximation':True,'rated':False,
                'engine_version':RULES_VERSION,'created_at':time.time()-elapsed,'completed_at':time.time(),'status':'completed' if complete else 'cancelled' if cancel else 'incomplete',
                'map':cfg.map,'map_id':game_map.id,'seed':cfg.seed,'preset':cfg.preset,'config':dataclasses.asdict(cfg),
                'team_agents':list(team_agents),'winner':world.winner if complete else None,'round_wins':world.wins.copy(),
                'rounds':world.round_history,'wall_seconds':round(elapsed,3),'sim_seconds':round(world.tick/60,3),
                'decisions':decisions,'seat_decisions':decisions*10,'seat_decisions_per_second':round(decisions*10/max(elapsed,.0001)),
                'players':[{k:copy_value(p[k]) for k in ['seat','team','kills','deaths','assists','damage','faults']} for p in world.players],
                'recorded':record,'map_diagnostics':{'component_count':game_map.component_count,'projection':game_map.projection,'native_collision':False}}
        temp=out/'summary.tmp';temp.write_text(json.dumps(result,ensure_ascii=False), encoding='utf-8');temp.replace(out/'summary.json')
        return result
    except BaseException:
        for writer in training:
            try:writer.close({'completed':False},False)
            except Exception:pass
        raise
    finally:
        if framefile:framefile.close()
        for policy in policies:
            if isinstance(policy,PythonPolicy):policy.close()


def copy_value(v):return round(v,3) if isinstance(v,float) else v


class IdlePolicy:
    def act(self,obs):return {}
