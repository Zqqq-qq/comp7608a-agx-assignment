"""Extract per-player state + recorded audio emitters from a frames.jsonl.gz (streaming).
usage: audio_extract.py <rec_dir> -> <rec_dir>/audio.npz (S[F,10,K] state, per-frame tick) + audio.jsonl (emitters with frame tick)."""
import gzip, json, sys, os
import numpy as np
rec = sys.argv[1]
K = ['x', 'y', 'z', 'vx', 'vy', 'vz', 'speed', 'step_distance', 'alive', 'grounded', 'crouch', 'walk', 'quiet', 'duck', 'sprinting', 'active_slot']
rows, ticks = [], []
out = open(os.path.join(rec, 'audio.jsonl'), 'w')
for line in gzip.open(os.path.join(rec, 'frames.jsonl.gz'), 'rt'):
    d = json.loads(line)
    ticks.append(d['tick'])
    rows.append([[float(p.get(k) or 0) if not isinstance(p.get(k), bool) else float(p.get(k)) for k in K] for p in d['players']])
    for a in d.get('audio_events') or []:
        a = {k: a[k] for k in ('kind', 'bank', 'position', 'source', 'local_only', 'remote_only', 'is_left', 'material', 'level', 'radius') if k in a}
        a['tick'] = d['tick']; out.write(json.dumps(a) + '\n')
np.savez_compressed(os.path.join(rec, 'audio.npz'), S=np.array(rows, np.float64), T=np.array(ticks), K=np.array(K))
print('frames', len(ticks))
