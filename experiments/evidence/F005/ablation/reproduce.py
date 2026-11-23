"""Prepare a fresh, hash-checked local copy, then reproduce all 80 matches."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[3]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lab',type=Path,required=True,help='Exact PR25 tools/fpslab checkout')
    parser.add_argument('--output',type=Path,required=True,help='New, non-existing experiment directory')
    parser.add_argument('--prepare-only',action='store_true',help='Verify assets and prepare files without running matches')
    args=parser.parse_args()
    lab=args.lab.resolve();out=args.output.resolve()
    if out.exists():parser.error('--output must not exist; historical results are never overwritten')
    required=json.loads((HERE/'lab-required-files.json').read_text())
    for name,h in required.items():
        path=lab/name
        if not path.is_file() or sha(path)!=h:parser.error('FPSLab asset missing or wrong hash: '+name)
    plan=json.loads((HERE/'plan.json').read_text())
    opponent=REPO/'fps/agent/agent.py'
    if not opponent.is_file() or sha(opponent)!=plan['opponent']['source_sha256']:
        parser.error('V3.1 source hash differs; use the pinned opponent commit in opponent.json')
    for label,meta in plan['variants'].items():
        if sha(HERE/'sources'/(label+'.py'))!=meta['sha256']:parser.error('Variant source differs: '+label)
    out.mkdir(parents=True)
    for name in required:
        dest=out/'lab'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(lab/name,dest)
    agents=out/'lab/data/agents';agents.mkdir(parents=True,exist_ok=True)
    for label,meta in plan['variants'].items():shutil.copy2(HERE/'sources'/(label+'.py'),agents/(meta['id']+'.py'))
    shutil.copy2(opponent,agents/(plan['opponent']['id']+'.py'))
    for name in ['plan.json','experiment.py','summarize.py']:shutil.copy2(HERE/name,out/name)
    print('Verified and prepared',out,flush=True)
    if not args.prepare_only:
        subprocess.run([sys.executable,str(out/'experiment.py')],cwd=out,check=True)
        subprocess.run([sys.executable,str(out/'summarize.py')],cwd=out,check=True)

if __name__=='__main__':main()
