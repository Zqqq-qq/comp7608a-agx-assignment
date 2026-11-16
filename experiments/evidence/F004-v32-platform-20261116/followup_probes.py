"""Legal-observation probes. Run after analyze.py has validated the exact files."""
import argparse
import collections
import hashlib
import json
import math
from pathlib import Path


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--archive',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    cases=[];groups={};defuse={};sources=[]
    for mm in json.loads((args.archive/'selected.json').read_text()):
        mid=mm['id'];path=next((args.archive/'matches'/mid).glob('training-*.jsonl'))
        sources.append(dict(match_id=mid,sha256=hashlib.file_digest(path.open('rb'),'sha256').hexdigest()))
        sites=[];c=collections.Counter();minimum=None
        with path.open() as stream:
            for line in stream:
                row=json.loads(line);o=row.get('observation')
                if not o:continue
                if 'map' in o:sites=o['map']['sites']
                me=o['me'];a=row['action']
                if o['phase']!='live' or not me['alive']:continue
                gun=me['weapons'][me['active_slot']];speed=math.hypot(me['vx'],me['vy'])
                if a.get('fire') and gun:
                    key=gun['id']+(' / speed>1.2' if speed>1.2 else ' / speed<=1.2')
                    g=groups.setdefault(key,dict(n=0,inaccuracy_sum=0.0));g['n']+=1;g['inaccuracy_sum']+=gun.get('inaccuracy',0)
                bomb=o['bomb'];pos=[me['x'],me['y'],me['z']]
                if o['side']=='defend' and bomb['state']=='planted' and bomb.get('position'):
                    d=math.dist(pos,bomb['position']);minimum=min(minimum if minimum is not None else math.inf,d)
                    c['known_planted_live_callbacks']+=1;c['distance_lt2_6']+=d<2.6
                    remain=(bomb['fuse_end_tick']-o['match_tick'])/60 if bomb.get('fuse_end_tick') is not None else None
                    sufficient=remain is None or remain>(5 if me['has_kit'] else 10)+.35
                    c['near_and_enough_time']+=d<2.6 and sufficient
                    c['near_enough_slow_grounded']+=d<2.6 and sufficient and speed<=.1 and me['grounded']
                if me['carrying_bomb'] and sites:
                    ds=[math.dist(pos,s['center']) for s in sites];near=min(range(len(sites)),key=ds.__getitem__);sel=(o['round_index']+o['seat']%2)%len(sites)
                    if ds[near]<sites[near]['radius']*.65 and ds[sel]>=sites[sel]['radius']*.65:
                        cases.append(dict(match_id=mid,round_index=o['round_index'],match_tick=o['match_tick'],nearest_site=sites[near].get('id'),selected_site=sites[sel].get('id'),nearest_distance_3d=ds[near],selected_distance_3d=ds[sel],speed=speed,grounded=me['grounded'],bomb_state=bomb['state'],visible_count=len(o['visible']),action=a))
        defuse[mid]=dict(counts=dict(c),minimum_known_bomb_distance_3d=minimum)
    out=dict(scope='Legal own observations only. Proximity is not official plant eligibility. Weapon/speed inaccuracy grouping is descriptive, not a causal effect.',analyzer_sha256=hashlib.file_digest(Path(__file__).open('rb'),'sha256').hexdigest(),sources=sources,near_other_site_cases=cases,fire_request_inaccuracy_by_active_gun_and_speed=groups,defuse_opportunities=defuse)
    args.out.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
    print('near-other-site callbacks',len(cases));print('defuse',defuse)


if __name__=='__main__':main()
