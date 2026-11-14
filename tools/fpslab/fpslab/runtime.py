import json
import selectors
import subprocess
import sys
import time
from pathlib import Path


class PythonPolicy:
    """One independent, persistent process per seat; trusted local files only."""
    def __init__(self,path,seat,seed,log_path):
        self.path=Path(path).resolve();self.errors=0;self.cpu_ms=0.0;self.calls=0
        self.log=Path(log_path).open('ab')
        self.process=subprocess.Popen([sys.executable,'-I',str(Path(__file__).with_name('worker.py')),str(self.path)],
                                      stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.log,
                                      text=False,bufsize=0,cwd=self.path.parent)
        self.selector=selectors.DefaultSelector();self.selector.register(self.process.stdout,selectors.EVENT_READ)
        self.buffer=b''
        try:
            self.request({'type':'init','context':{'seed':seed,'seat':seat,'role':0,'weights_dir':str(self.path.parent),'contract_id':'fpslab-approx-0.3'}},5)
        except BaseException:
            self.close()
            raise

    def request(self,row,timeout=.5):
        if self.process.poll() is not None:raise RuntimeError('Policy process exited')
        payload=json.dumps(row,allow_nan=False,separators=(',',':')).encode()+b'\n'
        self.process.stdin.write(payload);self.process.stdin.flush()
        deadline=time.monotonic()+timeout
        while b'\n' not in self.buffer:
            remaining=deadline-time.monotonic()
            if remaining<=0 or not self.selector.select(remaining):raise TimeoutError('Local policy callback exceeded time limit')
            chunk=self.process.stdout.read(65536)
            if not chunk:raise RuntimeError('Policy output closed')
            self.buffer+=chunk
            if len(self.buffer)>65536:raise ValueError('Policy response too large')
        line,self.buffer=self.buffer.split(b'\n',1);answer=json.loads(line)
        if not answer.get('ok'):raise RuntimeError(answer.get('error','Policy error'))
        self.cpu_ms+=answer.get('cpu_ms',0);self.calls+=1
        return answer['action']

    def act(self,observation):return self.request({'observation':observation})

    def close(self):
        if self.process.poll() is None:self.process.terminate()
        try:self.process.wait(timeout=1)
        except subprocess.TimeoutExpired:self.process.kill();self.process.wait()
        self.selector.close();self.log.close()
