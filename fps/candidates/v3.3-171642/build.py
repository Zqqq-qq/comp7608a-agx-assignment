"""Rebuild one-file agent from immutable v2 ZIP plus documented changes."""
import hashlib
from pathlib import Path
import zipfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
BASE=ROOT/'baselines/fps/python-agent-v2.zip'
EXPECTED='79541cbda794b2c135486cbe6a21d0d21911ea133ff218f9993bf9702abff4fa'
def build():
    assert hashlib.sha256(BASE.read_bytes()).hexdigest()==EXPECTED
    with zipfile.ZipFile(BASE) as z: original=z.read('agent.py').decode('utf-8')
    prefix=original.split('\n_player = Player()')[0].replace('class Player:', 'class BaselineV2:')
    result=prefix+'\n\n'+(HERE/'changes.py').read_text(encoding='utf-8')
    # Preserve LF/UTF-8 bytes even when rebuilding on Windows.
    (HERE/'agent.py').write_bytes(result.encode('utf-8'))
    return result
if __name__=='__main__':build()
