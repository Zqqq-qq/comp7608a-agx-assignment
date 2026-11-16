"""Recompute descriptive V3.2 feedback from a private owner archive; no training.

Public events are used offline, never supplied to the actor. Speeds/distances are
from the last lawful owner observation <=2 ticks before a fire event, not an
engine-time measurement or an exact per-shot target/accuracy label.
"""
import argparse
import bisect
import collections
import datetime
import gzip
import hashlib
import importlib.util
import json
import math
from pathlib import Path

PACKAGE = '743ccdc4f1b15280dae899d4e5af64b893100e321d65fcd63303ed6ad6f1ebbf'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def analyze(directory, match, validator, archive):
    mid = match['id']
    person = next(p for p in match['participants'] if p['display_name'] == 'Zqqq-qq')
    seat = person['seat']
    training = next(directory.glob('training-*.jsonl'))
    log = validator.TrainingLog(training)
    counts = collections.Counter()
    mini, ticks, sites = [], [], []
    closest_carrier = None
    windows, window, examples = 0, [], []
    rounds = {}
    for row in log.decisions():
        o, a = row['observation'], row['action']
        m, t = o['me'], o['match_tick']
        counts['decisions'] += 1
        counts['fault_decisions'] += row['fault']
        if 'map' in o:
            sites = o['map'].get('sites', [])
        live = o['phase'] == 'live' and m['alive']
        speed = math.hypot(m['vx'], m['vy'])
        visible = o.get('visible') or []
        near = min((math.hypot(e['x']-m['x'], e['y']-m['y']) for e in visible), default=None)
        slot = m.get('active_slot', 1)
        gun = m['weapons'][slot] if slot < len(m['weapons']) else None
        snapshot = dict(tick=t, round=o['round_index'], live=live, speed=speed,
                        visible_distance=near, gun=gun['id'] if gun else None)
        mini.append(snapshot)
        ticks.append(t)
        if not live:
            window = []
            continue
        counts['live_alive'] += 1
        counts['visible_live_alive'] += bool(visible)
        counts['attack_live_alive'] += o['side'] == 'attack'
        counts['defend_live_alive'] += o['side'] == 'defend'
        counts['carrying_live_alive'] += bool(m['carrying_bomb'])
        counts['fire_requests'] += bool(a.get('fire'))
        counts['fire_requests_speed_gt1_2'] += bool(a.get('fire')) and speed > 1.2
        counts['fire_requests_visible_farther25'] += bool(a.get('fire')) and near is not None and near > 25
        for use in ('plant', 'defuse', 'pickup'):
            counts[use+'_requests'] += a.get('use') == use
        counts['plant_progress_callbacks'] += (o['bomb'].get('plant_progress') or 0) > 0
        counts['defuse_progress_callbacks'] += (o['bomb'].get('defuse_progress') or 0) > 0
        if m['carrying_bomb'] and sites:
            distances = [math.dist([m['x'], m['y'], m['z']], s['center']) for s in sites]
            nearest = min(range(len(sites)), key=distances.__getitem__)
            closest_carrier = min(closest_carrier if closest_carrier is not None else math.inf, distances[nearest])
            counts['carrying_within_any_site_radius_3d'] += distances[nearest] < sites[nearest]['radius']
            counts['carrying_within_any_site_065radius_3d'] += distances[nearest] < sites[nearest]['radius']*.65
            selected = (o['round_index'] + o['seat'] % 2) % len(sites)
            counts['carrier_near_other_site_selected_far'] += (distances[nearest] < sites[nearest]['radius']*.65 and distances[selected] >= sites[selected]['radius']*.65)
        byround = rounds.setdefault(str(o['round_index']), collections.Counter())
        byround['alive_callbacks'] += 1
        byround['visible_callbacks'] += bool(visible)
        byround['carrying_callbacks'] += bool(m['carrying_bomb'])
        byround['fire_requests'] += bool(a.get('fire'))
        # Non-overlapping 10s windows: navigation diagnostic, not proof of collision.
        eligible = o['round_tick'] >= 1200 and not visible and a.get('use', 'none') == 'none' and not a.get('reload')
        if not eligible or (window and (window[0]['round'] != o['round_index'] or t-window[-1]['tick'] > 6)):
            window = []
        if eligible:
            window.append(dict(tick=t, round=o['round_index'], pos=[m['x'],m['y'],m['z']], moving=abs(a.get('move_forward',0))+abs(a.get('move_right',0)) > .1))
            if t-window[0]['tick'] >= 600:
                windows += 1
                moving = sum(x['moving'] for x in window)/len(window)
                displacement = math.dist(window[0]['pos'], window[-1]['pos'])
                if moving >= .8 and displacement < 1:
                    counts['low_progress_10s_windows'] += 1
                    examples.append(dict(round_index=o['round_index'], start_tick=window[0]['tick'], end_tick=t, moving_fraction=round(moving,4), displacement_m=round(displacement,4)))
                window = []
    validation = log.result()
    identity = validation['metadata']['participants'][0]
    assert validation['passed'], validation['errors']
    assert validation['metadata']['job_id'] == mid and identity['seat'] == seat
    assert identity['source_hash'] == PACKAGE, (mid, identity['source_hash'])
    events = [json.loads(line) for line in (directory/'public-events.jsonl').open() if line.strip()]
    fire_dist = collections.Counter()
    round_reasons = collections.Counter()
    purchases = collections.Counter()
    for e in events:
        typ = e.get('type')
        if typ == 'fire' and e.get('player') == seat:
            counts['actual_fire_events'] += 1
            i = bisect.bisect_right(ticks, e['match_tick'])-1
            if i >= 0 and 0 <= e['match_tick']-ticks[i] <= 2 and mini[i]['round'] == e['round_index']:
                x = mini[i]
                counts['fire_events_aligned_le2ticks'] += 1
                counts['fire_events_speed_gt1_2'] += x['speed'] > 1.2
                d = x['visible_distance']
                fire_dist['no_visible_in_last_observation' if d is None else ('gt25' if d > 25 else 'le25')] += 1
            else:
                counts['fire_events_unaligned'] += 1
        if typ == 'hit' and e.get('player') == seat:
            counts['hit_events'] += 1
            counts['hp_damage'] += e.get('hp_damage', 0)
        if typ == 'kill':
            counts['kills_in_attackers'] += seat in e.get('attackers', [])
            counts['deaths'] += e.get('target') == seat
        if typ == 'kill_reward' and e.get('killer') == seat:
            counts['kills_primary_kill_reward'] += 1
        for name in ('plant_start','plant_complete_detail','defuse_start','defuse_complete_detail'):
            counts[name] += typ == name and e.get('player') == seat
        if typ == 'buy' and e.get('seat') == seat:
            purchases[e['kind']] += 1
        if typ == 'round_end':
            round_reasons[e['reason']] += 1
            rounds.setdefault(str(e['round_index']), collections.Counter())['reason'] = e['reason']
    end = next(e for e in reversed(events) if e.get('type') == 'match_end')
    # Frame decode is a completeness sanity check, not official geometry validation.
    frames = directory/'public-frames.jsonl.gz'
    frame_count = 0
    with gzip.open(frames, 'rt') as f:
        for line in f:
            if line.strip():
                frame = json.loads(line)
                frame_count += 1
    files = [dict(kind=('training' if f.name.startswith('training') else f.name.split('.')[0]), path=str(f.relative_to(archive)), bytes=f.stat().st_size, sha256=sha(f)) for f in sorted(directory.glob('*jsonl*'))]
    own = end['round_wins'][person['team']]
    other = end['round_wins'][1-person['team']]
    result = dict(match_id=mid, created_at=match['created_at'], finished_at=match['finished_at'], rated=match.get('rated'), test_period=match.get('test_period'), map_id=next(json.loads(line)['observation']['map_id'] for line in training.open() if '"observation"' in line), seat_0_based=seat, initial_team=person['team'], platform_version_id=identity['version_id'], source_hash=identity['source_hash'], own_round_wins=own, opponent_round_wins=other, outcome='win' if own>other else ('loss' if own<other else 'draw'), counts=dict(counts), visible_distance_before_fire=dict(fire_dist), min_carrier_site_distance_3d=closest_carrier, navigation_windows=windows, low_progress_examples=examples[:8], round_reasons=dict(round_reasons), purchases=dict(purchases), decoded_frames=frame_count, files=files, validation=dict(passed=validation['passed'],rows=validation['rows'],decision_sha256=validation['sha256'],errors=validation['errors']))
    (directory/'training-validation.json').write_text(json.dumps(validation,ensure_ascii=False,indent=2))
    return result


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--archive',type=Path,required=True)
    p.add_argument('--validator-file',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    spec=importlib.util.spec_from_file_location('training_validator',a.validator_file)
    validator=importlib.util.module_from_spec(spec);spec.loader.exec_module(validator)
    results=[]
    for m in reversed(json.loads((a.archive/'selected.json').read_text())):
        row=analyze(a.archive/'matches'/m['id'],m,validator,a.archive);results.append(row)
        print(m['id'][:8],row['map_id'],row['own_round_wins'],row['opponent_round_wins'],row['counts'],flush=True)
    totals=collections.Counter()
    for row in results:totals.update(row['counts'])
    report=dict(generated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),package_sha256=PACKAGE,analyzer_sha256=sha(Path(__file__)),validator_sha256=sha(a.validator_file),scope='Latest five completed owner FPS matches at collection time; all source hashes checked. Descriptive, not controlled A/B. All now diagnostic, not heldout.',results=results,totals=dict(totals))
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':main()
