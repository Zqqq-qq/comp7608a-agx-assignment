"""Inspect frozen ZIP; optional replay of OWN observations, not game simulation.

Usage: python3 check_package.py [--training PATH] [--limit 2000] [--output PATH]
No AGX requests; the original ZIP and its ten sources remain unchanged.
"""
import argparse
import ast
import gzip
import hashlib
import importlib
import json
from pathlib import Path
import sys
import tempfile
import time
import zipfile


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--training', type=Path)
    ap.add_argument('--limit', type=int, default=2000)
    ap.add_argument('--output', type=Path)
    args = ap.parse_args()
    root = Path(__file__).resolve().parent
    manifest = json.loads((root / 'manifest.json').read_text())
    data = (root / 'submission_v22.zip').read_bytes()
    result = {'scope': 'package/import/graph checks; optional offline observation replay, NOT simulation or admission',
              'zip_sha256': hashlib.sha256(data).hexdigest(), 'files': [],
              'errors': [], 'python': sys.version.split()[0]}
    assert result['zip_sha256'] == manifest['zip']['sha256']
    started = time.process_time()
    with tempfile.TemporaryDirectory(prefix='agx-v22-check-') as td:
        with zipfile.ZipFile(root / 'submission_v22.zip') as z:
            assert z.testzip() is None
            assert sorted(z.namelist()) == sorted(f['path'] for f in manifest['files'])
            for f in manifest['files']:
                name = f['path']
                assert '/' not in name and name.endswith('.py')
                body = z.read(name)
                assert hashlib.sha256(body).hexdigest() == f['sha256']
                assert body == (root / name).read_bytes()
                assert len(body) < 256 * 1024
                compile(ast.parse(body), name, 'exec')
                (Path(td) / name).write_bytes(body)
                result['files'].append(name)
        assert manifest['total_source_bytes'] < 1024 * 1024
        sys.path.insert(0, td)
        # Import the actual ZIP contents, never a nearby installed module.
        agent = importlib.import_module('agent')
        for f in manifest['files']:
            mod = importlib.import_module(Path(f['path']).stem)
            assert Path(mod.__file__).resolve().parent == Path(td).resolve()
        agent.init({'seed': 1, 'seat': 0, 'role': 0, 'weights_dir': td})
        graphs = {}
        for map_id in agent.FEATURES['walkgraph_maps']:
            graph = agent.decode_walkgraph(map_id)
            assert graph and graph['nodes'] and graph['edges']
            graphs[map_id] = {'nodes': len(graph['nodes']), 'edges_keys': len(graph['edges'])}
        result['graphs'] = graphs
        result['active_features'] = agent.FEATURES
        result['package_cpu_seconds'] = round(time.process_time() - started, 6)
        if args.training:
            h = hashlib.sha256()
            with args.training.open('rb') as raw:
                for chunk in iter(lambda: raw.read(1024 * 1024), b''):
                    h.update(chunk)
            replay = {'source_file_sha256': h.hexdigest(), 'source_name': args.training.name,
                      'limit': args.limit, 'observations': 0, 'nonempty_actions': 0,
                      'phases': {}, 'maps': {}, 'direct_errors': [], 'observe_errors': []}
            open_log = gzip.open if args.training.suffix == '.gz' else open
            started = time.process_time()
            with open_log(args.training, 'rt') as log:
                for row_no, line in enumerate(log, 1):
                    row = json.loads(line)
                    o = row.get('observation')
                    if not isinstance(o, dict):
                        continue
                    replay['observations'] += 1
                    for key, name in [('phase', 'phases'), ('map_id', 'maps')]:
                        val = str(o.get(key))
                        replay[name][val] = replay[name].get(val, 0) + 1
                    # Bypass outer act()'s broad exception suppression to reveal defects.
                    try:
                        action = agent._player.act(o)
                        assert isinstance(action, dict)
                        json.dumps(action, allow_nan=False)
                        replay['nonempty_actions'] += bool(action)
                        agent._player.fired_last = bool(action.get('fire'))
                    except Exception as exc:
                        if len(replay['direct_errors']) < 10:
                            replay['direct_errors'].append({'row': row_no, 'error': repr(exc)})
                    try:
                        agent._player.observe(o)
                    except Exception as exc:
                        if len(replay['observe_errors']) < 10:
                            replay['observe_errors'].append({'row': row_no, 'error': repr(exc)})
                    if replay['observations'] >= args.limit:
                        break
            replay['cpu_seconds'] = round(time.process_time() - started, 6)
            replay['limit_note'] = 'Open-loop historical observations; no action changes the replay world; no official protocol validator, CPU container or score test.'
            result['offline_replay'] = replay
        result['status'] = 'checks_completed'
    output = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        args.output.write_text(output)
    print(output)


if __name__ == '__main__':
    main()
