"""Fixed four-arm local experiment. Metrics observe but never alter policies."""
from pathlib import Path
import collections
import concurrent.futures
import datetime
import json
import multiprocessing
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parent

def run_one(task):
    plan=json.loads((ROOT/'plan.json').read_text())
    sys.path.insert(0,str(ROOT/'lab'))
    from fpslab.runner import run_match
    from fpslab.runtime import PythonPolicy
    counters={}
    original=PythonPolicy.act
    def measured(self,obs):
        action=original(self,obs)
        seat=obs['seat']
        row=counters.setdefault(seat,collections.Counter())
        row['all_callbacks']+=1
        if obs['phase']=='live' and obs['me']['alive']:
            row['alive_live_callbacks']+=1
            visible=bool(obs['visible'] and not obs['me']['blind_ticks'])
            row['visible_callbacks']+=int(visible)
            row['fire_requests']+=int(bool(action.get('fire')))
            row['moving_requests']+=int(bool(action.get('move_forward') or action.get('move_right')))
            row['plant_requests']+=int(action.get('use')=='plant')
            row['defuse_requests']+=int(action.get('use')=='defuse')
            row['callbacks_with_any_sound']+=int(bool(obs.get('sounds')))
            directions={s.get('direction') for s in obs.get('sounds',[])
                        if s.get('type') in ('footstep','land_hard','land_soft')
                        and s.get('direction') in ('left','right') and s.get('distance_band')=='near'}
            row['callbacks_with_eligible_sound']+=int(len(directions)==1)
        return action
    PythonPolicy.act=measured
    label,mapname,seed,team=task
    taskid=f'{mapname}-{seed}-team{team}-{label}'
    agents=[None,None]
    agents[team]=plan['variants'][label]['id']
    agents[1-team]=plan['opponent']['id']
    out=ROOT/'runs'/taskid
    try:
        r=run_match({'map':mapname,'seed':seed,'preset':plan['preset']},agents,
                    output_root=ROOT/'runs',match_id=taskid,record=False)
        event_counts=[collections.Counter(),collections.Counter()]
        with (out/'public-events.jsonl').open() as stream:
            for line in stream:
                e=json.loads(line); seat=e.get('player')
                if isinstance(seat,int):event_counts[seat//5][e['type']]+=1
        candidate_players=[p for p in r['players'] if p['team']==team]
        c=collections.Counter()
        for seat,values in counters.items():
            if seat//5==team:c.update(values)
        own,opp=r['round_wins'][team],r['round_wins'][1-team]
        row=dict(task_id=taskid,variant=label,map=mapname,seed=seed,candidate_team=team,
            status=r['status'],winner=r['winner'],won=r['winner']==team if r['winner'] is not None else None,
            round_wins=own,round_losses=opp,round_win_share=own/(own+opp) if own+opp else None,
            candidate_kills=sum(p['kills'] for p in candidate_players),candidate_deaths=sum(p['deaths'] for p in candidate_players),
            candidate_damage=sum(p['damage'] for p in candidate_players),
            candidate_faults=sum(p['faults'] for p in candidate_players),all_faults=sum(p['faults'] for p in r['players']),
            actual_fire_events=event_counts[team]['fire'],plant_completions=event_counts[team]['plant_complete_detail'],
            defuse_completions=event_counts[team]['defuse_complete_detail'],
            candidate_counters=dict(c),all_seat_counters={str(k):dict(v) for k,v in counters.items()},
            wall_seconds=r['wall_seconds'],decisions=r['decisions'],full_summary=r)
        (out/'measured-result.json').write_text(json.dumps(row,ensure_ascii=False,indent=2)+'\n')
        return row
    except BaseException as exc:
        out.mkdir(parents=True,exist_ok=True)
        row=dict(task_id=taskid,variant=label,map=mapname,seed=seed,candidate_team=team,
                 status='experiment-error',error=str(exc),traceback=traceback.format_exc())
        (out/'experiment-error.json').write_text(json.dumps(row,ensure_ascii=False,indent=2)+'\n')
        return row
    finally:
        PythonPolicy.act=original

def main():
    plan=json.loads((ROOT/'plan.json').read_text())
    tasks=[(label,m,s,t) for m in plan['maps'] for s in plan['seeds'] for t in plan['candidate_teams'] for label in plan['variants']]
    results=[];pending=[]
    for task in tasks:
        label,m,s,t=task;p=ROOT/'runs'/f'{m}-{s}-team{t}-{label}'/'measured-result.json'
        if p.exists():results.append(json.loads(p.read_text()))
        else:pending.append(task)
    start=time.monotonic()
    ctx=multiprocessing.get_context('spawn')
    with concurrent.futures.ProcessPoolExecutor(max_workers=plan['workers'],mp_context=ctx) as pool:
        futures={pool.submit(run_one,t):t for t in pending}
        for future in concurrent.futures.as_completed(futures):
            row=future.result();results.append(row)
            (ROOT/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
            print(f"{len(results)}/{len(tasks)} {row['task_id']} {row['status']} "
                  f"{row.get('round_wins','?')}:{row.get('round_losses','?')} faults={row.get('all_faults','?')} "
                  f"elapsed={time.monotonic()-start:.1f}s",flush=True)
    (ROOT/'completed.json').write_text(json.dumps({'completed_at':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
        'count':len(results),'wall_seconds':time.monotonic()-start},indent=2)+'\n')
    assert len(results)==plan['num_matches']

if __name__=='__main__':main()
