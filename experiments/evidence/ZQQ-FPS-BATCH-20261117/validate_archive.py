"""Recompute batch manifest from retained originals; does not fetch private logs or train.
Public gzip/JSON validation must first be generated as public-validation.json.
Updates only validation summaries/manifest; original files are never overwritten.
"""
import pathlib,json,hashlib,importlib.util,shutil,datetime,gzip,collections
import argparse
ap=argparse.ArgumentParser()
ap.add_argument('--archive',required=True)
ap.add_argument('--validator-file',required=True)
ap.add_argument('--downloads',default=None)
args=ap.parse_args()
R=pathlib.Path(args.archive)
v=pathlib.Path(args.validator_file);spec=importlib.util.spec_from_file_location('training',v);V=importlib.util.module_from_spec(spec);spec.loader.exec_module(V)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
out=[];pub=json.loads((R/'public-validation.json').read_text())
for m in json.loads((R/'selected.json').read_text()):
 mid=m['id'];d=R/'matches'/mid;owner=next(x for x in m['participants'] if x['display_name']=='Zqqq-qq');p=(pathlib.Path(args.downloads)/f'training-{mid}.jsonl') if args.downloads else d/f'training-{mid}.jsonl';target=d/p.name
 if p.exists() and not target.exists():shutil.copy2(p,target)
 training=None
 if target.exists():
  ck=d/'training-validation.json'
  if True:  # Re-parse every existing owner log rather than trusting an old validation file.
   log=V.TrainingLog(target);faults=0
   for row in log.decisions():faults+=bool(row.get('fault'))
   ck.write_text(json.dumps(dict(result=log.result(),metadata=log.metadata,footer=log.footer,outcome=log.outcome,fault_decisions=faults),indent=2))
  check=json.loads(ck.read_text());meta=check['metadata'];ps=meta['participants'];who=ps[0] if len(ps)==1 else {};training=dict(path=str(target.relative_to(R)),bytes=target.stat().st_size,sha256=sha(target),passed=check['result']['passed'],rows=check['result']['rows'],fault_decisions=check['fault_decisions'],seat_matches=who.get('seat')==owner['seat'],match_matches=meta.get('job_id')==mid,version_id=who.get('version_id'),source_hash=who.get('source_hash'),agent_id=who.get('agent_id'),outcome_matches=check['outcome'].get('round_wins')==m['result'].get('round_wins'))
 static=json.loads((d/'public-static.jsonl').read_text());events=[json.loads(l) for l in (d/'public-events.jsonl').open() if l.strip()];seat=owner['seat'];counts=collections.Counter();damage=0
 for e in events:
  if e.get('type')=='kill_reward' and e.get('killer')==seat:counts['kills']+=1
  if e.get('type')=='kill' and e.get('target')==seat:counts['deaths']+=1
  if e.get('player')==seat:
   counts[e.get('type')]+=1
   if e.get('type')=='hit':damage+=e.get('hp_damage',0)
 score=m['result'].get('round_wins');team=owner['team'];row=dict(match_id=mid,created_at=m['created_at'],finished_at=m['finished_at'],status=m['status'],rated=m['rated'],test_period=m['test_period'],voided=m['result'].get('voided',False),seat_api=seat,team_initial=team,map=static.get('map',{}).get('id'),score_own=[score[team],score[1-team]] if score else None,stats=dict(kills=counts['kills'],deaths=counts['deaths'],hp_damage=round(damage,4),fire=counts['fire'],hit=counts['hit'],plant_complete=counts['plant_complete_detail'],defuse_complete=counts['defuse_complete_detail']),public_files=[x for x in pub if x['path'].startswith('matches/'+mid+'/')],training=training)
 out.append(row);print(mid[:8], 'training='+str(bool(training)),flush=True)
manifest=dict(generated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),account='Zqqq-qq',selection='Latest 10 owner-participated finished FPS matches by finished_at across API pages 0 and 100; fixed selected.json snapshot.',validator_commit='d486629a34ae4c200f264fbdb5b31c15e6cd1e70',validator_sha256=sha(v),matches=out)
(R/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
print('FILES',sum(len(x['public_files'])+bool(x['training']) for x in out),'/40')
