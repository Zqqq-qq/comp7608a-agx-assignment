import collections, hashlib, json, math, pathlib, time, sys
ROOT=pathlib.Path(sys.argv[1]).resolve()
OUT=pathlib.Path(sys.argv[2]).resolve();OUT.mkdir(parents=True,exist_ok=True)
manifest=json.loads((ROOT/'manifest.json').read_text());records=[];samples={};start=time.time()
for match in manifest['matches']:
    if match['voided'] or match['zip_sha256']!='79541cbda794b2c135486cbe6a21d0d21911ea133ff218f9993bf9702abff4fa':continue
    path=ROOT/next(f['path'] for f in match['files'] if f['kind']=='training');c=collections.Counter();guns=collections.Counter();anchor=None;prev=None;firstmap=None
    with path.open() as stream:
        for line in stream:
            row=json.loads(line)
            if 'observation' not in row:continue
            o=row['observation'];m=o['me'];a=row['action'];t=o['match_tick'];c['decisions']+=1
            if 'map' in o:firstmap=o['map']
            if not(m['alive'] and o['phase']=='live'):continue
            c['live_alive']+=1;speed=math.hypot(m['vx'],m['vy']);pos=(m['x'],m['y'],m['z']);visible=o['visible'];gun=(m['weapons'] or [None,None])[a.get('weapon_slot',1)]
            c['visible']+=bool(visible);c['blind']+=bool(m['blind_ticks']);c['requested_fire']+=bool(a.get('fire'));c['sounds']+=bool(o['sounds'])
            if a.get('fire'):
                guns[gun['id'] if gun else 'empty']+=1;c['fire_while_speed_gt_1_2']+=speed>1.2;c['fire_while_crouched']+=bool(m['crouch'])
            if visible:
                dist=min(math.hypot(e['x']-m['x'],e['y']-m['y']) for e in visible);c['visible_gt25']+=dist>25;c['visible_gt50']+=dist>50
                if not a.get('fire'):c['visible_no_fire']+=1
            moving=abs(a.get('move_forward',0))+abs(a.get('move_right',0))>0.1
            c['move_requested']+=moving
            if prev and prev[0]==o['round_index'] and 0<t-prev[1]<=6 and moving:
                c['move_less_1cm']+=math.dist(pos,prev[2])<0.01
            prev=(o['round_index'],t,pos)
            use=a.get('use')
            if use in ['plant','defuse','pickup']:
                c[use+'_requested']+=1;c[use+'_speed_gt_0_1']+=speed>0.1;c[use+'_airborne']+=not m['grounded']
            if gun:
                c['expired_reload_timestamp']+=bool(gun.get('reload_until') and gun['reload_until']<=t)
                c['empty_active']+=gun['ammo']==0
            if o['bomb'].get('defuse_progress'):c['defuse_progress']+=1
            key=None
            if visible and speed>1.2 and a.get('fire'):key='moving_fire'
            elif use in ['plant','defuse'] and speed>0.1:key='moving_'+use
            elif visible and dist>25:key='far_enemy'
            elif moving and prev and speed<0.02:key='blocked_move'
            if key and key not in samples:
                sample={'match_id':match['match_id'],'step':row['step']}
                # No private observations or maps are copied into derived evidence.
                samples[key]=sample
    result={'match_id':match['match_id'],'map':match['map'],'outcome':match['outcome'],'test_period':match['test_period'],'source_sha256':match['zip_sha256'],'training_file_sha256':next(f['sha256'] for f in match['files'] if f['kind']=='training'),'counts':dict(c),'fire_requests_by_weapon':dict(guns),'public_events':match['statistics']};records.append(result);print(match['match_id'][:8],c['live_alive'],c['visible'],flush=True)
total=collections.Counter()
for row in records:total.update(row['counts'])
out={'source_archive':'PR #30 / '+str(ROOT),'scope':'19 nonvoid own v2-code matches across five maps; voided v1 excluded; descriptive diagnosis not causal effect','rows':records,'totals':dict(total),'elapsed_wall_s':time.time()-start,'sample_keys':list(samples)}
(OUT/'diagnosis.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
# Selected private observations stay in the original restricted archive.
print(json.dumps(out['totals'],indent=2),flush=True)
