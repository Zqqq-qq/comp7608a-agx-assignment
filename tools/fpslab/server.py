#!/usr/bin/env python3
"""Loopback-only FPS Lab server; Python 3.10+, no third-party dependency."""
import argparse
import ast
import concurrent.futures
import csv
import gzip
import hashlib
import io
import json
import mimetypes
import re
import threading
import time
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from fpslab.engine import Config, RULES_VERSION
from fpslab.maps import ROOT, Map, map_list
from fpslab.policies import BUILTINS
from fpslab.runner import run_match, resolve_agent

DATA=ROOT/'data';MATCHES=DATA/'matches';AGENTS=DATA/'agents';BATCHES=DATA/'batches'
for directory in (MATCHES,AGENTS,BATCHES):directory.mkdir(exist_ok=True)
JOBS={};LOCK=threading.RLock();POOL=concurrent.futures.ThreadPoolExecutor(max_workers=2)
MAP_CACHE={}


def agent_list():
    rows=[{'id':k,'name':v['name'],'description':v['description'],'kind':'builtin','trusted':True,'params':v['params']} for k,v in BUILTINS.items()]
    rows.append({'id':'official-v2','name':'AGX 官方 v2 · 适配测试','description':'原样 Python 策略；仅检查本地兼容性，不代表官方引擎','kind':'python','trusted':True})
    rows.append({'id':'peer-how-v31','name':'HowseaonLink v3.1 · 兼容检查','description':'PR #22 原样候选，仅本地接口检查，不表示已用于该场比赛','kind':'python','trusted':True})
    for path in sorted(AGENTS.glob('*.json')):
        try:rows.append(json.loads(path.read_text(encoding='utf-8')))
        except (ValueError,OSError):pass
    return rows


def summaries():
    rows=[]
    for p in MATCHES.glob('*/summary.json'):
        try:rows.append(json.loads(p.read_text(encoding='utf-8')))
        except (ValueError,OSError):pass
    return sorted(rows,key=lambda r:r.get('completed_at',0),reverse=True)


def state(job_id,**updates):
    with LOCK:JOBS[job_id].update(updates)


def simulate(job_id,payload):
    try:
        state(job_id,status='running')
        result=run_match(payload.get('config'),payload.get('teams',['baseline','cautious']),payload.get('params'),
            match_id=job_id,progress=lambda row:state(job_id,progress=row),
            cancelled=lambda:JOBS[job_id].get('cancel_requested',False))
        state(job_id,status=result['status'],result=result)
    except Exception as exc:
        state(job_id,status='failed',error=type(exc).__name__+': '+str(exc))
        (MATCHES/job_id).mkdir(exist_ok=True)
        (MATCHES/job_id/'failure.log').write_text(traceback.format_exc(), encoding='utf-8')


def batch_run(job_id,payload):
    try:
        state(job_id,status='running');cfg=dict(payload.get('config',{}))
        count=payload.get('count',4);base=cfg.get('seed',42);rows=[]
        maps=payload.get('maps') or [cfg.get('map','arena')]
        for i in range(count):
            if JOBS[job_id].get('cancel_requested'):break
            current=dict(cfg,seed=(base+i//2)%2**32,map=maps[(i//2)%len(maps)])
            # Paired seeds with swapped teams reduce (but do not remove) starting-side bias.
            teams=list(payload.get('teams',['baseline','cautious']))
            if i%2:teams.reverse()
            result=run_match(current,teams,record=False)
            candidate_team=1 if i%2 else 0
            candidate_score=.5 if result['winner'] is None else float(result['winner']==candidate_team)
            rows.append({'id':result['id'],'seed':current['seed'],'map':current['map'],'team0':teams[0],
                'team1':teams[1],'rounds0':result['round_wins'][0],'rounds1':result['round_wins'][1],
                'candidate_team':candidate_team,'candidate_score':candidate_score,'status':result['status'],
                'faults':sum(p['faults'] for p in result['players']),'wall_seconds':result['wall_seconds']})
            healthy=[r for r in rows if r['status']=='completed' and r['faults']==0]
            state(job_id,progress={'completed':i+1,'total':count,'candidate_score':round(sum(r['candidate_score'] for r in healthy)/len(healthy),3) if healthy else None})
        report={'id':job_id,'kind':'paired-batch','origin':'fpslab-local','approximation':True,
                'config':cfg,'teams':payload.get('teams'),'rows':rows,'created_at':time.time(),
                'status':'completed' if len(rows)==count else 'cancelled','scoring':'Team-0 candidate paired across sides; draws=0.5. Local proxy only.'}
        (BATCHES/(job_id+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2), encoding='utf-8')
        state(job_id,status=report['status'],result=report)
    except Exception as exc:state(job_id,status='failed',error=str(exc))


class Handler(BaseHTTPRequestHandler):
    server_version='FPSLab/0.3'

    def log_message(self,fmt,*args):
        if ' /api/jobs/' not in (args[0] if args else ''):super().log_message(fmt,*args)

    def local(self):
        host=self.headers.get('Host','').split(':')[0]
        origin=self.headers.get('Origin')
        if host not in ('localhost','127.0.0.1'):raise PermissionError('Loopback host required')
        if origin and origin not in ('http://localhost:%d'%self.server.server_port,'http://127.0.0.1:%d'%self.server.server_port):raise PermissionError('Same-origin requests required')

    def send(self,data,status=200,content_type='application/json; charset=utf-8',filename=None):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(status);self.send_header('Content-Type',content_type);self.send_header('Content-Length',str(len(data)))
        self.send_header('X-Content-Type-Options','nosniff');self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; script-src 'self'")
        if filename:self.send_header('Content-Disposition','attachment; filename="'+filename+'"')
        self.end_headers();self.wfile.write(data)

    def do_GET(self):
        try:self.local();self.get()
        except (ValueError,KeyError,FileNotFoundError) as e:self.send({'error':str(e)},404)
        except PermissionError as e:self.send({'error':str(e)},403)
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception as e:traceback.print_exc();self.send({'error':str(e)},500)

    def get(self):
        u=urlparse(self.path);path=u.path
        if path=='/api/status':
            return self.send({'name':'FPS Lab','version':'0.3.0','engine':RULES_VERSION,'backend':'CPU / Python',
                'approximation':True,'maps':map_list(),'agents':agent_list(),'matches':len(summaries()),
                'capabilities':['local_matches','per_seat_logs','replay','paired_batch','trusted_python_agents','layered_candidate_navigation','coarse_prism_sight','log_calibration_cli','utility_state_machine','smoke_flash_effects','item_ledger','categorical_audio','triangle_asset_import'],
                'missing':['official_physics','cuda_backend','native_collision_geometry','calibrated_utility_dynamics','complete_weapon_modes','online_rankings']})
        if path=='/api/matches':return self.send(summaries()[:100])
        if path=='/api/agents':return self.send(agent_list())
        if path.startswith('/api/maps/'):
            name=path.rsplit('/',1)[1]
            if name not in MAP_CACHE:MAP_CACHE[name]=Map(name).public()
            return self.send(MAP_CACHE[name])
        if path.startswith('/api/jobs/'):
            jid=path.rsplit('/',1)[1]
            with LOCK:row=dict(JOBS[jid])
            return self.send(row)
        m=re.fullmatch(r'/api/matches/([a-f0-9-]{36})(?:/(replay|download))?',path)
        if m:
            folder=MATCHES/m[1];action=m[2]
            if not action:return self.send(json.loads((folder/'summary.json').read_text(encoding='utf-8')))
            if action=='replay':
                with gzip.open(folder/'public-frames.jsonl.gz', 'rt', encoding='utf-8') as f:frames=[json.loads(x) for x in f]
                events=[json.loads(x) for x in (folder/'public-events.jsonl').read_text(encoding='utf-8').splitlines()]
                return self.send({'frames':frames,'events':events,'approximation':True})
            name=parse_qs(u.query).get('file',['manifest.json'])[0]
            allowed={'manifest.json','summary.json','source-snapshot.zip','public-static.json','public-events.jsonl','public-frames.jsonl.gz'}|{'training-seat%d.jsonl.gz'%i for i in range(10)}
            if name not in allowed:raise ValueError('Unknown export')
            return self.send((folder/name).read_bytes(),content_type='application/octet-stream',filename=name)
        m=re.fullmatch(r'/api/batches/([a-f0-9-]{36})/download',path)
        if m:
            report=json.loads((BATCHES/(m[1]+'.json')).read_text(encoding='utf-8'));buf=io.StringIO()
            if report['rows']:
                writer=csv.DictWriter(buf,fieldnames=list(report['rows'][0]));writer.writeheader();writer.writerows(report['rows'])
            return self.send(buf.getvalue().encode('utf-8-sig'),content_type='text/csv; charset=utf-8',filename='paired-batch.csv')
        rel='index.html' if path=='/' else path.lstrip('/')
        file=(ROOT/'web'/rel).resolve()
        if not file.is_relative_to((ROOT/'web').resolve()) or not file.is_file():raise FileNotFoundError('Not found')
        return self.send(file.read_bytes(),content_type=mimetypes.guess_type(file.name)[0] or 'application/octet-stream')

    def do_POST(self):
        try:
            self.local();size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=300000:raise ValueError('Request size limit is 300 KB')
            payload=json.loads(self.rfile.read(size));self.post(urlparse(self.path).path,payload)
        except PermissionError as e:self.send({'error':str(e)},403)
        except (ValueError,KeyError,TypeError,SyntaxError) as e:self.send({'error':str(e)},400)
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception as e:traceback.print_exc();self.send({'error':str(e)},500)

    def post(self,path,payload):
        if path=='/api/agents':
            if payload.get('trusted') is not True:raise ValueError('Only register code you explicitly trust')
            source=payload.get('source','')
            if not isinstance(source,str) or len(source.encode())>256*1024:raise ValueError('Python file too large')
            tree=ast.parse(source)
            if not any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name=='act' for n in tree.body):raise ValueError('A top-level act(observation) function is required')
            digest=hashlib.sha256(source.encode()).hexdigest();aid='local-'+digest[:16]
            (AGENTS/(aid+'.py')).write_text(source, encoding='utf-8')
            row={'id':aid,'name':str(payload.get('name','本地策略'))[:64],'description':'用户信任的本地 Python 文件；独立进程运行','kind':'python','trusted':True,'sha256':digest,'created_at':time.time()}
            (AGENTS/(aid+'.json')).write_text(json.dumps(row,ensure_ascii=False), encoding='utf-8');return self.send(row,201)
        if path in ('/api/matches','/api/batches'):
            cfg=Config.from_dict(payload.get('config'))
            teams=payload.get('teams',['baseline','cautious'])
            if not isinstance(teams,list) or len(teams)!=2:raise ValueError('Choose two team agents')
            for name in teams:resolve_agent(name)
            if path=='/api/batches':
                count=payload.get('count',4)
                if type(count) is not int or not 2<=count<=20 or count%2:raise ValueError('Batch size must be an even integer, 2–20')
                for name in payload.get('maps',[]):
                    if name not in [x['id'] for x in map_list()]:raise ValueError('Unknown map')
            with LOCK:
                if sum(r['status'] in ('queued','running') for r in JOBS.values())>=2:raise ValueError('Two jobs already active; wait or cancel')
                jid=str(uuid.uuid4());JOBS[jid]={'id':jid,'kind':'match' if path=='/api/matches' else 'batch','status':'queued','progress':{},'created_at':time.time()}
            POOL.submit(simulate if path=='/api/matches' else batch_run,jid,payload)
            return self.send(JOBS[jid],202)
        m=re.fullmatch(r'/api/jobs/([a-f0-9-]{36})/cancel',path)
        if m:state(m[1],cancel_requested=True);return self.send({'requested':True})
        raise ValueError('Unknown API route')


def main():
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8765);args=p.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    print('FPS Lab local preview: http://127.0.0.1:%d'%server.server_port,flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        for job in JOBS.values():job['cancel_requested']=True
        server.server_close();POOL.shutdown(wait=True,cancel_futures=True)


if __name__=='__main__':main()
