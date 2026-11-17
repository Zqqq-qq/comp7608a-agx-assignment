"""Optional five-map approximate-engine smoke, never an AGX strength result."""
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
LAB=Path(sys.argv[1]).resolve()
OUT=Path(sys.argv[2]).resolve()
sys.path.insert(0,str(LAB))
from fpslab.runner import run_match

CANDIDATE=ROOT/(sys.argv[3] if len(sys.argv)>3 else 'fps/candidates/v3.3-171630')
source=(CANDIDATE/'agent.py').read_bytes()
sha=hashlib.sha256(source).hexdigest();name='local-'+sha[:16]
folder=LAB/'data/agents';folder.mkdir(parents=True,exist_ok=True)
(folder/(name+'.py')).write_bytes(source)
results=[]
for i,mapname in enumerate(['dust2','mirage','borgo','molo','nevaio']):
    teams=[name,'official-v2'] if i%2==0 else ['official-v2',name]
    row=run_match({'map':mapname,'seed':15330+i,'preset':'quick'},teams,output_root=str(OUT/'raw'))
    results.append({k:row[k] for k in ['id','origin','approximation','rated','status','map','seed','preset','team_agents','round_wins','decisions','wall_seconds','players']})
    print(mapname,row['status'],sum(p['faults'] for p in row['players']),'wall',row['wall_seconds'],flush=True)
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'summary.json').write_text(json.dumps({'scope':'Short approximate-engine compatibility only; not official alignment or policy strength','candidate_source_sha256':sha,'runs':results},ensure_ascii=False,indent=2))
