"""Audit the diagnosed wrong-site callbacks without asserting future outcomes."""
import argparse,hashlib,importlib.util,json,math
from pathlib import Path
ap=argparse.ArgumentParser();ap.add_argument('--archive',required=True);ap.add_argument('--out',required=True);a=ap.parse_args()
R=Path(a.archive);source=Path(__file__).resolve().parents[2]/'fps/candidates/v3.3-171630/agent.py'
sp=importlib.util.spec_from_file_location('site_audit',source);v=importlib.util.module_from_spec(sp);sp.loader.exec_module(v)
manifest=json.loads((R/'manifest.json').read_text());rows=[]
for item in manifest['matches']:
    if not item['training']:continue
    p=v.Player()
    for line in (R/item['training']['path']).open():
        r=json.loads(line);o=r.get('observation')
        if not o:continue
        action=p.act(o);m=o['me']
        if o['phase']!='live' or not m['alive'] or not m['carrying_bomb'] or (o['bomb'].get('plant_progress') or 0)>0:continue
        pos=[m['x'],m['y'],m['z']];sites=p.sites
        if not sites:continue
        selected=sites[(o['round_index']+o['seat']%2)%len(sites)]
        in_zone=[s for s in sites if (p.plant_zones.get(s['id']) or {}).get('polygon') and p.in_plant_zone(pos,s)]
        if in_zone and selected not in in_zone:
            braking=action.get('move_forward')==0 and action.get('move_right')==0 and not action.get('fire') and not action.get('reload')
            assert braking or action.get('use')=='plant'
            rows.append(dict(match_id=item['match_id'],match_tick=o['match_tick'],round_index=o['round_index'],old_site=selected['id'],legal_zone=[s['id'] for s in in_zone],speed=math.hypot(m['vx'],m['vy']),new_action=action))
Path(a.out).write_text(json.dumps(dict(scope='Recorded inputs only: braking does not prove a completed plant in a new trajectory',candidate_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),wrong_site_callbacks=len(rows),rows=rows),ensure_ascii=False,indent=2)+'\n')
print('wrong-site callbacks safely handled:',len(rows))
