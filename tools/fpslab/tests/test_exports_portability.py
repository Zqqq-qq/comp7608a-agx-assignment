"""Corrupt-export rejection and host portability, not AGX engine conformance."""
import copy
import gzip
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from fpslab.calibration import audit
from fpslab.engine import Config, World
from fpslab.maps import Map, ROOT
from fpslab.runner import SOURCE_HASHES, run_match
from fpslab.runtime import PythonPolicy
from fpslab.training import verify
from lab import fit_motion


def wire(row, ending=b'\n'):
    return json.dumps(row, ensure_ascii=False, separators=(',', ':')).encode('utf-8') + ending


def export(official=False, typed=False, ending=b'\n'):
    world = World(Config.from_dict({'map': 'arena', 'seed': 42}), Map('arena'))
    meta = {'type': 'metadata', 'schema': 'fpslab.training-export.v1', 'job_id': 'fixture',
            'seat': 0, 'label': '中文测试'}
    if official:
        meta.pop('seat')
        meta.update(schema='agent-tournament.training-export.v2', participants=[{'seat': 0}])
    rows = []
    for tick in (0, 3, 6):
        obs = copy.deepcopy(world.observe(0, first=tick == 0))
        obs['match_tick'] = tick
        row = {'seat': 0, 'step': tick, 'observation': obs, 'action': {},
               'applied_action': {}, 'fault': False}
        if typed:
            row['type'] = 'decision'
        rows.append(wire(row, ending))
    footer = {'type': 'export_complete', 'complete': True, 'rows': len(rows),
              'raw_bytes': sum(map(len, rows)), 'sha256': hashlib.sha256(b''.join(rows)).hexdigest()}
    if official:
        footer['seat_calls'] = {'0': 3}
    return [wire(meta, ending), *rows,
            wire({'type': 'outcome', 'completed': True}, ending), wire(footer, ending)]


class ExportChecks(unittest.TestCase):
    def check_bad(self, lines):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'bad.jsonl'
            p.write_bytes(b''.join(lines))
            self.assertFalse(verify(p)['passed'])
            self.assertFalse(audit(p)['integrity']['passed'])
            self.assertFalse(fit_motion(p)['validation']['passed'])

    def test_valid_local_and_official_plain_gzip_typed_and_crlf(self):
        with tempfile.TemporaryDirectory() as folder:
            for official in (False, True):
                for typed in (False, True):
                    for ending in (b'\n', b'\r\n'):
                        for compressed in (False, True):
                            with self.subTest(official=official, typed=typed, ending=ending, gzip=compressed):
                                p = Path(folder) / ('data.jsonl.gz' if compressed else 'data.jsonl')
                                data = b''.join(export(official, typed, ending))
                                p.write_bytes(gzip.compress(data) if compressed else data)
                                result = verify(p)
                                self.assertTrue(result['passed'], result['errors'])
                                self.assertEqual(result['rows'], 3)
                                self.assertEqual(result['decoded_file_sha256'], hashlib.sha256(data).hexdigest())
                                self.assertTrue(audit(p)['integrity']['passed'])

    def test_trailing_metadata_cannot_replace_original_seat(self):
        lines = export()
        meta = json.loads(lines[0]); meta['seat'] = 9
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'bad.jsonl'
            p.write_bytes(b''.join(lines + [wire(meta)]))
            for result in (verify(p), audit(p)):
                self.assertFalse(result.get('integrity', result)['passed'])
                self.assertEqual(result['metadata']['seat'], 0)

    def test_duplicate_or_misplaced_records(self):
        original = export()
        cases = [original[:1] + original, original + [original[-1]],
                 original + [wire({'type': 'outcome'})], original + [b'\n'],
                 original[1:], original[:-2] + [original[-1]],
                 original[:-1], original[:2] + [original[-2]] + original[2:],
                 original[:-2] + [original[-2], original[1], original[-1]]]
        for i, lines in enumerate(cases):
            with self.subTest(case=i):
                self.check_bad(lines)

    def test_deleted_or_modified_decision_fails_original_digest(self):
        lines = export()
        self.check_bad(lines[:1] + lines[2:])
        row = json.loads(lines[1]); row['action'] = {'fire': True}
        self.check_bad([lines[0], wire(row), *lines[2:]])

    def test_seat_binding_and_step_order_checked_even_with_recomputed_digest(self):
        for key in ('row-seat', 'observation-seat', 'step', 'fault'):
            with self.subTest(key=key):
                lines = export()
                row = json.loads(lines[2])
                if key == 'row-seat': row['seat'] = 9
                elif key == 'observation-seat': row['observation']['seat'] = 9
                elif key == 'step': row['step'] = 0
                else: row['fault'] = 'false'
                lines[2] = wire(row)
                footer = json.loads(lines[-1]); raw = b''.join(lines[1:-2])
                footer.update(raw_bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
                lines[-1] = wire(footer)
                self.check_bad(lines)

    def test_wrong_or_duplicate_metadata_identity(self):
        for update in ({'seat': True}, {'seat': 10}, {'job_id': ''}, {'schema': 'unknown'}):
            with self.subTest(update=update):
                lines = export(); meta = json.loads(lines[0]); meta.update(update)
                self.check_bad([wire(meta), *lines[1:]])
        lines = export(True); meta = json.loads(lines[0]); meta['participants'] *= 2
        self.check_bad([wire(meta), *lines[1:]])

    def test_duplicate_json_keys_and_nonfinite_numbers_rejected(self):
        lines = export()
        self.check_bad([lines[0].replace(b'"seat":0', b'"seat":9,"seat":0'), *lines[1:]])
        self.check_bad([lines[0], b'{"type":"decision","x":NaN}\n', *lines[2:]])
        self.check_bad([lines[0], b'not-json\n', *lines[2:]])

    def test_official_seat_calls_and_incomplete_footer_rejected(self):
        for update in ({'seat_calls': {'0': 2}}, {'complete': False}, {'rows': True}):
            with self.subTest(update=update):
                lines = export(True); footer = json.loads(lines[-1]); footer.update(update)
                self.check_bad([*lines[:-1], wire(footer)])

    def test_truncated_gzip_is_not_complete(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'broken.jsonl.gz'
            p.write_bytes(gzip.compress(b''.join(export()))[:-8])
            self.assertFalse(verify(p)['passed'])

    def test_cli_verify_audit_calibrate_reject_bad_structure(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'bad.jsonl'; p.write_bytes(b''.join(export() + [wire({'type': 'metadata', 'seat': 9})]))
            for command in ('verify', 'audit', 'calibrate'):
                args = [sys.executable, str(ROOT / 'lab.py'), command, str(p)]
                output = Path(folder) / (command + '.json')
                if command != 'verify': args.extend(['--output', str(output)])
                # Reproduce Windows JSON stdout failure on any host, rather
                # than relying on the test runner's default locale.
                env = dict(os.environ, PYTHONIOENCODING='cp1252')
                result = subprocess.run(args, capture_output=True, timeout=15, env=env)
                self.assertEqual(result.returncode, 1, result.stderr)
                report = json.loads(result.stdout if command == 'verify' else output.read_bytes())
                check = report if command == 'verify' else report['integrity' if command == 'audit' else 'validation']
                self.assertFalse(check['passed'])


class PortabilityChecks(unittest.TestCase):
    def test_utf8_maps_recording_and_server_indexes_with_legacy_default(self):
        import server
        real_open = Path.open
        def legacy_open(path, *args, **kwargs):
            mode = kwargs.get('mode', args[0] if args else 'r')
            if 'b' not in mode and not kwargs.get('encoding'):
                kwargs['encoding'] = 'cp936'
            return real_open(path, *args, **kwargs)
        with tempfile.TemporaryDirectory() as folder, patch.object(Path, 'open', legacy_open):
            game_map = Map('dust2')
            self.assertTrue(game_map.cells)
            result = run_match({'map': 'dust2', 'buy_seconds': .05, 'live_seconds': .05,
                                'post_seconds': .05}, output_root=folder, match_id='utf8')
            self.assertEqual(result['status'], 'completed')
            self.assertTrue(verify(Path(folder) / 'utf8/training-seat0.jsonl.gz')['passed'])
            agents = Path(folder) / 'agents'; agents.mkdir()
            (agents / 'test.json').write_text(json.dumps({'name': '中文队员'}, ensure_ascii=False), encoding='utf-8')
            with patch.object(server, 'AGENTS', agents), patch.object(server, 'MATCHES', Path(folder)):
                self.assertTrue(any(r.get('name') == '中文队员' for r in server.agent_list()))
                self.assertEqual(server.summaries()[0]['id'], 'utf8')

    def test_source_snapshot_keys_are_portable(self):
        self.assertIn('fpslab/policies.py', SOURCE_HASHES)
        self.assertEqual(PureWindowsPath('fpslab/policies.py').as_posix(), 'fpslab/policies.py')
        self.assertFalse(any('\\' in key for key in SOURCE_HASHES))

    def test_independent_persistent_policy_processes_and_large_pipe_write(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'agent.py'
            p.write_text('count=0\ndef act(o):\n global count\n count+=1\n return {"signal":count}\n', encoding='utf-8')
            a = PythonPolicy(p, 0, 1, Path(folder) / 'a.log')
            b = PythonPolicy(p, 1, 1, Path(folder) / 'b.log')
            try:
                self.assertEqual(a.act({'large': 'x' * 200000})['signal'], 1)
                self.assertEqual(a.act({})['signal'], 2)
                self.assertEqual(b.act({})['signal'], 1)
            finally:
                a.close(); b.close()

    def test_policy_timeout_closes_worker(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'agent.py'
            p.write_text('import time\ndef act(o):\n time.sleep(10)\n return {}\n', encoding='utf-8')
            policy = PythonPolicy(p, 0, 1, Path(folder) / 'stderr.log')
            start = time.monotonic()
            try:
                with self.assertRaises(TimeoutError):
                    policy.request({'observation': {}}, timeout=.05)
                self.assertIsNotNone(policy.process.poll())
                self.assertLess(time.monotonic() - start, 4)
            finally:
                policy.close()

    def test_oversized_policy_response_closes_worker(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'agent.py'
            p.write_text('def act(o):\n return {"junk":"x"*70000}\n', encoding='utf-8')
            policy = PythonPolicy(p, 0, 1, Path(folder) / 'stderr.log')
            try:
                with self.assertRaises(ValueError): policy.act({})
                self.assertIsNotNone(policy.process.poll())
            finally:
                policy.close()


if __name__ == '__main__':
    unittest.main()
