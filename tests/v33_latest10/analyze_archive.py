import argparse,pathlib,json,math,collections,bisect,hashlib
ap=argparse.ArgumentParser();ap.add_argument('--archive',required=True);ap.add_argument('--out',required=True);a=ap.parse_args();R=pathlib.Path(a.archive);M=json.loads((R/'manifest.json').read_text());results=[]
def inside(x,y,poly):
 c=False
 for i,p in enumerate(poly):
  q=poly[i-1];dx=q[0]-p[0];dy=q[1]-p[1];cross=(x-p[0])*dy-(y-p[1])*dx
  if abs(cross)<1e-7 and min(p[0],q[0])-1e-7<=x<=max(p[0],q[0])+1e-7 and min(p[1],q[1])-1e-7<=y<=max(p[1],q[1])+1e-7:return True
  if (p[1]>y)!=(q[1]>y) and x<(q[0]-p[0])*(y-p[1])/(q[1]-p[1])+p[0]:c=not c
 return c
for item in M['matches']:
 t=item['training']
 if not t:continue
 cs=collections.Counter();examples=[];sites=[];zones={};times=[];snaps=[];window=[];windows=[]
 path=R/t['path']
 for line in path.open():
  row=json.loads(line);o=row.get('observation')
  if not o:continue
  act=row.get('action') or {};m=o['me'];tick=o['match_tick'];speed=math.hypot(m['vx'],m['vy']);live=o['phase']=='live' and m['alive']
  if o.get('map'):sites=o['map']['sites'];zones=o['map'].get('plant_zones') or {}
  times.append(tick);snaps.append((o['round_index'],speed,live))
  if not live:window=[];continue
  cs['live_alive']+=1;cs['visible']+=bool(o['visible']);cs['fire_requests']+=bool(act.get('fire'));cs['moving_fire_requests']+=bool(act.get('fire')) and speed>1.2;cs['plant_requests']+=act.get('use')=='plant';cs['defuse_requests']+=act.get('use')=='defuse'
  if m['carrying_bomb'] and sites:
   cs['carrier_callbacks']+=1;selected=sites[(o['round_index']+o['seat']%2)%len(sites)];pos=[m['x'],m['y'],m['z']]
   qualified=[]
   for s in sites:
    z=zones.get(s['id'],{});poly=z.get('polygon')
    if poly and z.get('min_z',-math.inf)<=pos[2]<=z.get('max_z',math.inf) and inside(pos[0],pos[1],poly):qualified.append(s)
   if qualified and not act.get('use') and o['bomb'].get('plant_progress',0) in (None,0):
    cs['in_legal_zone_not_requesting_plant']+=1
    if selected['id'] not in [s['id'] for s in qualified]:cs['wrong_selected_site_in_legal_zone']+=1
    if len(examples)<8:examples.append(dict(tick=tick,round=o['round_index'],selected=selected['id'],zones=[s['id'] for s in qualified],speed=speed,grounded=m['grounded'],visible=len(o['visible'])))
  eligible=o['round_tick']>=1200 and not o['visible'] and act.get('use','none')=='none' and not act.get('reload')
  if not eligible or window and (window[0][1]!=o['round_index'] or tick-window[-1][0]>6):window=[]
  if eligible:
   window.append((tick,o['round_index'],(m['x'],m['y'],m['z']),abs(act.get('move_forward',0))+abs(act.get('move_right',0))>.1))
   if tick-window[0][0]>=600:
    cs['windows']+=1
    if sum(w[3] for w in window)/len(window)>=.8 and math.dist(window[0][2],window[-1][2])<1:
     cs['low_progress_windows']+=1;windows.append(dict(start=window[0][0],end=tick,round=o['round_index']))
    window=[]
 for line in (path.parent/'public-events.jsonl').open():
  e=json.loads(line)
  if e.get('type')!='fire' or e.get('player')!=item['seat_api']:continue
  i=bisect.bisect_right(times,e['match_tick'])-1
  if i>=0 and e['match_tick']-times[i]<=2 and snaps[i][0]==e['round_index']:
   cs['matched_actual_fires']+=1;cs['moving_actual_fires']+=snaps[i][1]>1.2
 results.append(dict(match_id=item['match_id'],source_sha256=t['sha256'],counts=dict(cs),site_examples=examples,low_progress_windows=windows))
 print(item['match_id'][:8],dict(cs),flush=True)
cs=collections.Counter()
for r in results:cs.update(r['counts'])
public=collections.Counter();scores=collections.Counter()
for m in M['matches']:
 public.update(m['stats']);score=m['score_own'];scores['win' if score[0]>score[1] else 'loss' if score[0]<score[1] else 'draw']+=1
out=dict(scope='10 public matches; 6 owner logs, all already used for diagnosis; missing 4 owner logs; not held-out or causal A/B',public_totals=dict(public),scores=dict(scores),legal_log_totals=dict(cs),matches=results)
pathlib.Path(a.out).write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
