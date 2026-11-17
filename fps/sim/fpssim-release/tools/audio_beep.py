"""Reconstruct the deterministic bomb-beep schedule (ticks since plant_complete) from the union of sampled beeps over all plants."""
import json, glob, os, collections
import numpy as np
R = './fps_data/data/rec'
seen = collections.defaultdict(set); frames_cov = collections.Counter(); nplants = 0
for d in glob.glob(f'{R}/*/audio.jsonl'):
    j = os.path.dirname(d)
    ev = [json.loads(l) for l in open(f'{j}/events.jsonl')]
    plants = [(e['match_tick'], e['fuse_end_tick']) for e in ev if e['type'] == 'plant_complete']
    ends = {e['round_index']: e['match_tick'] for e in ev if e['type'] == 'round_end'}
    T = np.load(f'{j}/audio.npz')['T']
    for p0, p1 in plants:
        nplants += 1
        sel = T[(T >= p0) & (T <= p1)]
        for t in sel: frames_cov[int(t - p0)] += 1       # this offset was observable for this plant
    for l in open(d):
        a = json.loads(l)
        if a['kind'].startswith('bomb_beep'):
            p = [x for x in plants if x[0] <= a['tick'] <= x[1]]
            if p: seen[a['kind']].add(a['tick'] - p[-1][0])
allb = sorted(seen['bomb_beep'] | seen['bomb_beep_fast'])
print('plants', nplants, 'distinct beep offsets', len(allb))
unobs = [o for o in range(0, 2401) if frames_cov[o] == 0]
print('offsets never observed:', len(unobs))
# offsets observed (frame present) but never a beep -> confirmed silent
print('slow beeps (offset):', sorted(seen['bomb_beep']))
print('fast beeps (offset):', sorted(seen['bomb_beep_fast']))
d = np.diff(allb); print('gaps:', d.tolist())
