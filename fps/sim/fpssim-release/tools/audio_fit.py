"""Fit the footstep emission rule on recorded emitters (frames keep only emitters of their own tick).
Per player, per-tick quantities are linearly interpolated between frames; candidate rules are scored on frame ticks."""
import numpy as np, json, collections, sys, itertools
games = sys.argv[1:]
data = []
for j in games:
    d = np.load(f'{j}/audio.npz'); S = d['S']; T = d['T']; K = list(d['K']); c = {k: i for i, k in enumerate(K)}
    rec = collections.defaultdict(set)
    for l in open(f'{j}/audio.jsonl'):
        a = json.loads(l)
        if a['kind'] == 'footstep' and a.get('remote_only'): rec[a['source']].add(a['tick'])
    data.append((S, T, c, rec))


def run(L, vmin, carry, reset_on_quiet, gate='speed', vreset=1.0, use_disp=True):
    tp = fp = fn = 0; tol_tp = tol_n_pred = tol_rec_hit = tol_n_rec = 0
    for S, T, c, rec in data:
        frame_ticks = set(T.tolist())
        for s in range(10):
            acc = 0.0; pred = set()
            for f in range(1, len(T)):
                t0, t1 = T[f - 1], T[f]
                a, b = S[f - 1, s], S[f, s]
                if b[c['alive']] < .5 or a[c['alive']] < .5: acc = 0.0; continue
                n = t1 - t0
                if n <= 0 or n > 3: acc = 0.0; continue
                quiet = b[c['walk']] > .5 or b[c['crouch']] > .5
                for k in range(1, n + 1):
                    t = t0 + k
                    sd_prev = a[c['step_distance']] + (b[c['step_distance']] - a[c['step_distance']]) * (k - 1) / n
                    sd_now = a[c['step_distance']] + (b[c['step_distance']] - a[c['step_distance']]) * k / n
                    step = sd_now - sd_prev
                    spd = step * 60 if use_disp else a[c['speed']] + (b[c['speed']] - a[c['speed']]) * k / n
                    ok = b[c['grounded']] > .5 and vmin <= spd <= 12.0 and not quiet
                    emit = False
                    if ok:
                        acc += step
                        if acc >= L:
                            emit = True
                            acc = (acc % L) if carry else 0.0
                    elif reset_on_quiet and (quiet or spd < vreset):
                        acc = 0.0
                    if emit: pred.add(t)
                    if t in frame_ticks:
                        r = t in rec[s]
                        tp += emit and r; fp += emit and not r; fn += r and not emit
            for t in pred:
                if t in frame_ticks:
                    tol_n_pred += 1; tol_tp += any((t + dd) in rec[s] for dd in (-1, 0, 1))
            for t in rec[s]:
                tol_n_rec += 1; tol_rec_hit += any((t + dd) in pred for dd in (-1, 0, 1))
    p = tp / max(1, tp + fp); r = tp / max(1, tp + fn)
    print('   +-1 tick: precision %.4f recall %.4f' % (tol_tp / max(1, tol_n_pred), tol_rec_hit / max(1, tol_n_rec)), flush=True)
    return tp, fp, fn, p, r, 2 * p * r / max(1e-9, p + r)


best = []
for L, vmin, carry, rq, ud in [(1.85, 2.5, True, True, False), (1.85, 2.5, True, True, True)]:
    res = run(L, vmin, carry, rq, use_disp=ud)
    best.append((res[-1], L, vmin, carry, rq, ud, res[:5]))
    print('L %.2f vmin %.1f carry %d reset(quiet|<1) %d disp-speed %d -> tp %d fp %d fn %d  P %.4f R %.4f F1 %.4f' % ((L, vmin, carry, rq, ud) + res), flush=True)
best.sort(reverse=True); print('BEST', best[:2])
