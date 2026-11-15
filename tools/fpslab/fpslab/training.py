"""Streaming structural and decision-byte checks for local and AGX exports.

The footer hashes decision bytes only. This is not metadata authentication,
proof of a healthy match, or a full observation-contract validator.
"""
import collections
import gzip
import hashlib
import json
from pathlib import Path


def _object(pairs):
    row = {}
    for key, value in pairs:
        if key in row:
            raise ValueError('Duplicate JSON key: ' + key)
        row[key] = value
    return row


def _nonfinite(value):
    raise ValueError('Non-finite JSON number: ' + value)


def _integer(value):
    return type(value) is int and value >= 0


class TrainingLog:
    """Consume decisions once, then inspect result(); invalid rows never yield."""
    def __init__(self, path):
        self.path = Path(path)
        self.metadata = self.footer = self.outcome = None
        self.errors = []
        self.rows = self.size = 0
        self.hash = hashlib.sha256()
        self.file_hash = hashlib.sha256()
        self.seat_calls = collections.Counter()
        self.seats = set()
        self.last_step = {}
        self._used = self._done = False
        self._decoded_complete = False

    def _metadata(self, row):
        schema = row.get('schema')
        if not isinstance(row.get('job_id'), str) or not row['job_id']:
            raise ValueError('metadata requires job_id')
        if schema == 'fpslab.training-export.v1':
            seats = [row.get('seat')]
        elif schema == 'agent-tournament.training-export.v2':
            people = row.get('participants')
            if not isinstance(people, list) or not people or any(not isinstance(p, dict) for p in people):
                raise ValueError('AGX v2 metadata requires participants')
            seats = [p.get('seat') for p in people]
        else:
            raise ValueError('Unsupported training schema: ' + str(schema))
        if any(not _integer(s) or s >= 10 for s in seats) or len(set(seats)) != len(seats):
            raise ValueError('Invalid or duplicate metadata seats')
        self.seats = set(seats)
        self.metadata = row

    def _decision(self, row):
        seat, step, obs = row.get('seat'), row.get('step'), row.get('observation')
        if not _integer(seat) or seat not in self.seats:
            raise ValueError('Decision seat not bound by metadata')
        if not _integer(step) or step <= self.last_step.get(seat, -1):
            raise ValueError('Decision step must increase per seat')
        if not isinstance(obs, dict) or type(obs.get('seat')) is not int or obs['seat'] != seat:
            raise ValueError('Observation seat does not match decision seat')
        if not isinstance(row.get('action'), dict) or not isinstance(row.get('applied_action'), dict):
            raise ValueError('Decision requires action and applied_action objects')
        if type(row.get('fault')) is not bool:
            raise ValueError('Decision requires a boolean fault')
        self.last_step[seat] = step
        self.seat_calls[seat] += 1

    def decisions(self):
        if self._used:
            raise RuntimeError('TrainingLog is single-use')
        self._used = True
        state = 'metadata'
        line = 0
        try:
            opener = gzip.open if self.path.suffix == '.gz' else open
            with opener(self.path, 'rb') as stream:
                for line, raw in enumerate(stream, 1):
                    self.file_hash.update(raw)
                    row = json.loads(raw.decode('utf-8'), object_pairs_hook=_object,
                                     parse_constant=_nonfinite)
                    if not isinstance(row, dict):
                        raise ValueError('Each record must be a JSON object')
                    kind = row.get('type')
                    if state == 'finished':
                        raise ValueError('Record after export_complete')
                    if state == 'metadata':
                        if kind != 'metadata':
                            raise ValueError('First record must be metadata')
                        self._metadata(row)
                        state = 'decisions'
                    elif kind == 'metadata':
                        raise ValueError('Duplicate or misplaced metadata')
                    elif kind == 'outcome':
                        if state != 'decisions' or 'observation' in row:
                            raise ValueError('Duplicate or misplaced outcome')
                        self.outcome = row
                        state = 'footer'
                    elif kind == 'export_complete':
                        if state != 'footer' or 'observation' in row:
                            raise ValueError('export_complete must follow outcome')
                        self.footer = row
                        state = 'finished'
                    elif state == 'decisions' and kind in (None, 'decision') and 'observation' in row:
                        self._decision(row)
                        self.hash.update(raw)
                        self.rows += 1
                        self.size += len(raw)
                        yield row
                    else:
                        raise ValueError('Unknown or out-of-order record')
            self._decoded_complete = True
        except (OSError, EOFError, ValueError) as exc:
            self.errors.append('line %d: %s' % (line, exc))
        if state != 'finished':
            self.errors.append('Missing final outcome/export_complete sequence')
        footer = self.footer or {}
        if footer.get('complete') is not True:
            self.errors.append('Export is not complete')
        if not _integer(footer.get('rows')) or footer.get('rows') != self.rows:
            self.errors.append('Decision row count mismatch')
        if not _integer(footer.get('raw_bytes')) or footer.get('raw_bytes') != self.size:
            self.errors.append('Decision byte count mismatch')
        if footer.get('sha256') != self.hash.hexdigest():
            self.errors.append('Decision SHA-256 mismatch')
        if (self.metadata and self.metadata.get('schema') == 'fpslab.training-export.v1'
                and (self.outcome or {}).get('completed') is not True):
            self.errors.append('Local outcome is not completed')
        if self.metadata and self.metadata.get('schema') == 'agent-tournament.training-export.v2':
            calls = footer.get('seat_calls')
            if (not isinstance(calls, dict) or any(not _integer(v) for v in calls.values())
                    or calls != {str(s): self.seat_calls[s] for s in self.seats}):
                self.errors.append('AGX per-seat call count mismatch')
        self._done = True

    def result(self):
        return {'passed': self._done and not self.errors, 'metadata': self.metadata,
                'footer': self.footer, 'outcome': self.outcome, 'rows': self.rows,
                'raw_bytes': self.size, 'sha256': self.hash.hexdigest(),
                'decoded_file_sha256': self.file_hash.hexdigest() if self._decoded_complete else None,
                'errors': list(self.errors),
                'scope': 'Structure, seat binding and decision-byte integrity only; not metadata authentication or match health.'}


def verify(path):
    log = TrainingLog(path)
    for _ in log.decisions():
        pass
    return log.result()
