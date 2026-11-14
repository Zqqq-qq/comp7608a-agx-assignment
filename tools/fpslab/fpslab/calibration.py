"""Auditable checks on real per-seat exports, never full-engine conformance tests."""
import collections
import gzip
import hashlib
import json
import math
import statistics
from pathlib import Path
from .combat import CATALOG, clock_ticks, velocity, reload_commit_ticks


def audit(path):
    path=Path(path);digest=hashlib.sha256();rowhash=hashlib.sha256();count=size=0
    previous=None;stops=[];shots={};reloads=set();switches=set();sounds=collections.Counter()
    actions=collections.Counter();metadata=footer=None;rounds=set();faults=0
    opener=gzip.open if path.suffix=='.gz' else open
    with opener(path,'rb') as f:
        for raw in f:
            digest.update(raw);row=json.loads(raw)
            if row.get('type')=='metadata':metadata=row
            if row.get('type')=='export_complete':footer=row
            if 'observation' not in row:continue
            rowhash.update(raw);count+=1;size+=len(raw)
            o=row['observation'];m=o['me'];a=row.get('applied_action') or row.get('action',{})
            g=(m.get('weapons') or [None]*3)[m.get('active_slot',1)] or {}
            faults+=bool(row.get('fault'));rounds.add(o['round_index'])
            sounds.update(s.get('type','unknown') for s in o.get('sounds',[]))
            actions.update(k for k,v in a.items() if v is True or k in ('use','throw') and v!='none')
            if g.get('last_shot') is not None:
                key=(o['round_index'],g.get('item_id'),g.get('id'),g['last_shot'])
                shots[key]={'round_index':o['round_index'],'weapon':g['id'],
                    'last_shot':g['last_shot'],'observed_interval_ticks':g['shot_ready']-g['last_shot']}
            if g.get('reload_until'):reloads.add((o['round_index'],g.get('id'),g['reload_until']))
            if m.get('switch_until',0)>o['match_tick']:switches.add((o['round_index'],m['switch_until']))
            v=(m.get('vx',0),m.get('vy',0));speed=math.hypot(*v)
            if previous:
                old,om,oa,og,ov,old_speed=previous;dt=(o['match_tick']-old['match_tick'])/60
                same=(o['round_index']==old['round_index'] and o['phase']==old['phase']=='live'
                    and m['alive'] and om['alive'] and m.get('grounded') and om.get('grounded')
                    and abs(m.get('vz',0))+abs(om.get('vz',0))<1e-6 and abs(dt-.05)<1e-8
                    and m['hp']==om['hp'] and m['crouch']==om['crouch'] and g.get('id')==og.get('id')
                    and oa.get('use','none')=='none' and not oa.get('move_forward') and not oa.get('move_right')
                    and not oa.get('jump') and not oa.get('climb') and not row.get('fault')
                    and not oa.get('sprint') and oa.get('ladder','none')=='none')
                if same and old_speed>.8 and .1<speed<old_speed and sum(x*y for x,y in zip(v,ov))/(speed*old_speed)>.99999:
                    stops.append({'round':o['round_index'],'weapon':g.get('id'),'old_v':ov,'new_v':v,
                                  'deceleration':(old_speed-speed)/dt})
            previous=(o,m,a,g,v,speed)
    integrity=bool(footer and footer.get('complete') is True and footer.get('rows')==count
        and footer.get('raw_bytes')==size and footer.get('sha256')==rowhash.hexdigest())
    split=sorted(rounds)[max(1,len(rounds)*2//3)] if len(rounds)>1 else None
    fit=[s for s in stops if split is not None and s['round']<split]
    holdout=[s for s in stops if split is not None and s['round']>=split]
    bins=collections.Counter(round(s['deceleration'],2) for s in fit)
    candidate=bins.most_common(1)[0][0] if bins else None
    def errors(samples,deceleration,legacy=False):
        if not samples or deceleration is None:return None
        errors=[]
        for s in samples:
            vx,vy=s['old_v']
            for _ in range(3):
                if legacy:
                    vx-=math.copysign(min(abs(vx),deceleration/60),vx)
                    vy-=math.copysign(min(abs(vy),deceleration/60),vy)
                else:vx,vy=velocity(vx,vy,0,0,10,deceleration,1/60)
            errors.append(math.hypot(vx-s['new_v'][0],vy-s['new_v'][1]))
        return {'samples':len(errors),'mean_velocity_error_m_s':statistics.mean(errors),
                'median_velocity_error_m_s':statistics.median(errors),'p90_velocity_error_m_s':sorted(errors)[int((len(errors)-1)*.9)]}
    clocks=[]
    for shot in shots.values():
        gun=CATALOG.get(shot['weapon'])
        expected=clock_ticks(gun['interval']) if gun else None
        clocks.append(dict(shot,expected_catalog_ticks=expected,matched=expected==shot['observed_interval_ticks']))
    return {'schema':'fpslab.real-log-audit.v1','source_file':path.name,'decoded_file_sha256':digest.hexdigest(),
        'metadata':metadata,'integrity':{'passed':integrity,'decision_rows':count,'raw_bytes':size,'sha256':rowhash.hexdigest()},
        'fault_decisions':faults,'coverage':{'round_indices':sorted(rounds),'actions':dict(actions),'sound_types':dict(sounds),
            'distinct_shots':len(clocks),'observed_reload_endpoints':len(reloads),'observed_switch_endpoints':len(switches)},
        'shot_clock_check':{'checks':clocks,'matched':sum(c['matched'] for c in clocks),'total':len(clocks),
            'meaning':'Only already-observed last_shot -> shot_ready values; not trigger, reload, hit or full engine validation.'},
        'stopping':{'selection':'Same round/live/alive/grounded, dt=.05, no vertical speed, HP/weapon/posture unchanged, previous action zero move/no jump/climb/use/sprint/ladder, .1<next speed<old speed, old>.8, velocity cosine>.99999. Collision and other hidden constraints may remain.',
            'split':'Earlier 2/3 round indices fit, remaining round indices hold out, SAME match; no independent-match validation.',
            'split_round_index':split,'fit_samples':len(fit),'heldout_samples':len(holdout),
            'fit_estimator':'Most frequent 0.01 m/s² deceleration bin; exploratory, not a proven dynamics identification.',
            'candidate_deceleration_m_s2':candidate,'dominant_bin_samples':bins.most_common(1)[0][1] if bins else 0,
            'fit':errors(fit,candidate),'heldout':errors(holdout,candidate),
            'heldout_old_axis_model_16':errors(holdout,16,True),'heldout_new_vector_model_default_16':errors(holdout,16),
            'auto_applied':False,'why_not_applied':'Single match and residual confounding; acceleration/friction are not established across weapons/maps/postures.'},
        'blocked':{'native_geometry':'Need authoritative geometry/probe or real collision/visibility windows across floors.',
            'damage':'Need aligned hit events + victim own HP/armor/helmet and weapon/distance/parts; no guessing enemy private state.',
            'reload_and_trigger':'Need actual reload/switch/hold/release histories, preferably across independent matches.',
            'utilities':'Need throw prime/release/cancel, public projectile/events, own sounds/visibility/blind state.',
            'independent_validation':'Need more complete per-seat logs, whole-match holdout, multiple maps/sides.'},
        'warning':'A log audit is neither an official-engine lockstep comparison nor evidence of AGX win-rate improvement.'}


def audit_combat(events_path,frames_path):
    """Teacher-forced armor transfer check using public replay for analysis ONLY.
    Observed hit amount is supplied by AGX. This does not predict whether a shot hits.
    """
    from .combat import armor_damage
    events_path,frames_path=Path(events_path),Path(frames_path)
    events=[json.loads(s) for s in events_path.open()]
    fires={(e['match_tick'],e['player']):e for e in events if e.get('type')=='fire'}
    hits=[e for e in events if e.get('type')=='hit' and e.get('kind')=='bullet']
    checks=[];excluded=collections.Counter();cache={};previous=None
    opener=gzip.open if frames_path.suffix=='.gz' else open
    with opener(frames_path,'rt') as frames:
        following=json.loads(next(frames,'null'))
        for hit in hits:
            while following and following['match_tick']<hit['match_tick']:
                previous=following;following=json.loads(next(frames,'null'));cache={}
            fire=fires.get((hit['match_tick'],hit.get('player')))
            gun=CATALOG.get((fire or {}).get('weapon'))
            if previous is None or hit['match_tick']-previous['match_tick']>6 or not gun:
                excluded['missing_close_pre_hit_frame_or_weapon']+=1;continue
            if previous['round_index']!=hit['round_index']:
                excluded['round_boundary']+=1;continue
            target=next((q for q in previous['players'] if q['seat']==hit['target']),None)
            if not target or any(k not in target for k in ('armor','helmet','hp')):
                excluded['missing_public_armor_state']+=1;continue
            victim=cache.setdefault(hit['target'],dict(target))
            damage,spent=armor_damage(hit['amount'],victim['armor'],gun['armorRatio'],victim['helmet'],hit['part'])
            hp_error=abs(damage-hit['hp_damage']);armor_error=abs(spent-hit['armor_absorbed'])
            checks.append({'event_id':hit.get('event_id'),'tick':hit['match_tick'],'round_index':hit['round_index'],
                'weapon':fire['weapon'],'part':hit['part'],'pre_frame_gap_ticks':hit['match_tick']-previous['match_tick'],
                'hp_error':hp_error,'armor_error':armor_error,'matched':max(hp_error,armor_error)<1e-6})
            # Apply preceding observed hits within the same frame interval; never use
            # a later frame (future health/armor) as the pre-hit condition.
            victim['armor']=max(0,victim['armor']-hit['armor_absorbed']);victim['hp']-=hit['hp_damage']
    reload_checks=[];starts={}
    for e in events:
        kind=e.get('type');key=(e.get('round_index'),e.get('player'),e.get('weapon'))
        if kind=='reload_start':starts[key]=e
        if kind in ('reload_commit','reload_finish') and key in starts:
            start=starts[key];gun=CATALOG.get(e.get('weapon'))
            if not gun:continue
            total=clock_ticks(gun['reload']);expected=reload_commit_ticks(e['weapon'],total,start.get('empty',False)) if kind=='reload_commit' else total
            observed=e['match_tick']-start['match_tick']
            reload_checks.append({'kind':kind,'weapon':e['weapon'],'observed_ticks':observed,
                                  'local_hypothesis_ticks':expected,'matched':observed==expected})
    def sha(path):
        h=hashlib.sha256()
        with path.open('rb') as f:
            for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
        return h.hexdigest()
    return {'schema':'fpslab.public-armor-audit.v1','source_files':[
            {'name':p.name,'file_sha256':sha(p)} for p in (events_path,frames_path)],
        'method':'Observed AGX hit amount + preceding public victim armor/helmet + catalog armorRatio. Predict HP/armor transfer only, maintaining earlier hit deltas within each frame gap.',
        'hit_events':len(hits),'aligned':len(checks),'matched':sum(c['matched'] for c in checks),
        'max_hp_error':max((c['hp_error'] for c in checks),default=None),
        'max_armor_error':max((c['armor_error'] for c in checks),default=None),
        'reload_event_checks':reload_checks,'parts':dict(collections.Counter(c['part'] for c in checks)),'excluded':dict(excluded),'checks':checks,
        'scope':'One supplied match per report. Raw damage, hit occurrence/part, penetration, trajectory and victim starting state are supplied, not independently reproduced. Sparse pre-hit frames may miss non-hit equipment changes. No independent-match validation.',
        'actor_input':'Public full-state replay used only for offline calibration; never added to observation or policy input.'}
