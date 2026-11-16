"""Trusted per-seat policies. Pipe I/O uses threads on Windows and POSIX."""
import concurrent.futures
import json
import subprocess
import sys
import time
from pathlib import Path


class PythonPolicy:
    """One persistent process per seat; this is not an OS security sandbox."""
    def __init__(self, path, seat, seed, log_path):
        self.path = Path(path).resolve()
        self.errors = 0
        self.cpu_ms = 0.0
        self.calls = 0
        self.closed = False
        self.log = Path(log_path).open('ab')
        self.io = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        try:
            self.process = subprocess.Popen(
                [sys.executable, '-I', str(Path(__file__).with_name('worker.py')), str(self.path)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log,
                bufsize=0, cwd=self.path.parent)
            self.request({'type': 'init', 'context': {'seed': seed, 'seat': seat, 'role': 0,
                'weights_dir': str(self.path.parent), 'contract_id': 'fpslab-approx-0.3'}}, 5)
        except BaseException:
            self.close()
            raise

    def _exchange(self, payload):
        # Windows selectors do not support subprocess pipes. A persistent I/O
        # thread also puts pipe writes under the callback deadline.
        remaining = memoryview(payload)
        while remaining:
            count = self.process.stdin.write(remaining)
            if not count:
                raise RuntimeError('Policy input closed')
            remaining = remaining[count:]
        self.process.stdin.flush()
        line = self.process.stdout.readline(65537)
        if len(line) > 65536:
            raise ValueError('Policy response too large')
        if not line or not line.endswith(b'\n'):
            raise RuntimeError('Policy output closed or incomplete')
        answer = json.loads(line)
        if not isinstance(answer, dict) or answer.get('ok') is not True:
            raise RuntimeError(answer.get('error', 'Policy error') if isinstance(answer, dict) else 'Policy error')
        return answer

    def request(self, row, timeout=.5):
        if self.closed or self.process.poll() is not None:
            raise RuntimeError('Policy process exited')
        payload = json.dumps(row, allow_nan=False, separators=(',', ':')).encode('utf-8') + b'\n'
        deadline = time.monotonic() + timeout
        future = self.io.submit(self._exchange, payload)
        try:
            answer = future.result(timeout=max(0, deadline - time.monotonic()))
        except concurrent.futures.TimeoutError as exc:
            self.close()
            raise TimeoutError('Local policy callback exceeded time limit') from exc
        except BaseException:
            self.close()
            raise
        self.cpu_ms += answer.get('cpu_ms', 0)
        self.calls += 1
        return answer['action']

    def act(self, observation):
        return self.request({'observation': observation})

    def close(self):
        if self.closed:
            return
        self.closed = True
        process = getattr(self, 'process', None)
        if process is not None:
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        # Killing the worker closes its pipes, releasing blocked read/write I/O.
        self.io.shutdown(wait=True, cancel_futures=True)
        if process is not None:
            process.stdin.close()
            process.stdout.close()
        self.log.close()
