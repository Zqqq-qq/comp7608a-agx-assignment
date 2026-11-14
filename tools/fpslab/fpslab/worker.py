"""Trusted Python policy subprocess. Process separation is NOT an OS security sandbox."""
import contextlib
import json
import runpy
import sys
import time
from pathlib import Path


def main():
    source=Path(sys.argv[1]).resolve()
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU,(90,91))
    except (ImportError,ValueError):pass
    # stdout is reserved for the protocol; policy prints go to stderr.
    with contextlib.redirect_stdout(sys.stderr):namespace=runpy.run_path(str(source))
    for line in sys.stdin:
        start=time.process_time()
        try:
            request=json.loads(line)
            with contextlib.redirect_stdout(sys.stderr):
                if request.get('type')=='init':
                    if callable(namespace.get('init')):namespace['init'](request['context'])
                    result={}
                else:result=namespace['act'](request['observation'])
            response={'ok':True,'action':result,'cpu_ms':(time.process_time()-start)*1000}
            wire=json.dumps(response,allow_nan=False,separators=(',',':'))
        except BaseException as e:
            wire=json.dumps({'ok':False,'error':type(e).__name__+': '+str(e)[:250]})
        print(wire,flush=True)


if __name__=='__main__':main()
