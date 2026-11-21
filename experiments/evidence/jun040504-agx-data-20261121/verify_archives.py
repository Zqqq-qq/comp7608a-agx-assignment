"""Verify downloaded AGX data archives using only the Python standard library."""
import argparse,gzip,hashlib,json,zipfile
from pathlib import Path

def verify(manifest,root):
    data=json.loads(Path(manifest).read_text());entries=data['matches'] if isinstance(data,dict) else data
    seen=set();rows_total=0
    for entry in entries:
        mid=entry['match']['id'];assert mid not in seen;seen.add(mid)
        file=Path(root)/entry['archive_name'];digest=hashlib.sha256(file.read_bytes()).hexdigest()
        assert digest==entry['archive_sha256'] and file.stat().st_size==entry['archive_bytes'],(mid,'archive identity')
        with zipfile.ZipFile(file) as z:
            assert z.testzip() is None
            for name in z.namelist():assert name.startswith(mid+'/') and '..' not in Path(name).parts
            info=json.loads(z.read(mid+'/verification.json'));metadata=None;footer=None;rows=raw=0;payload=hashlib.sha256();whole=hashlib.sha256()
            with z.open(mid+'/training.jsonl.gz') as packed,gzip.GzipFile(fileobj=packed) as f:
                for line in f:
                    whole.update(line);row=json.loads(line)
                    if row.get('type')=='metadata':metadata=row
                    if row.get('type')=='export_complete':footer=row
                    if 'observation' in row:rows+=1;raw+=len(line);payload.update(line)
            assert metadata and metadata['job_id']==mid
            assert whole.hexdigest()==info['training_raw_sha256']==entry['verification']['training_raw_sha256']
            assert footer and footer['complete'] is True and footer['rows']==rows and footer['raw_bytes']==raw and footer['sha256']==payload.hexdigest()
            for component in info['components']:
                h=hashlib.sha256();size=0
                with z.open(mid+'/'+component['name']) as packed,gzip.GzipFile(fileobj=packed) as f:
                    for block in iter(lambda:f.read(1048576),b''):h.update(block);size+=len(block)
                assert h.hexdigest()==component['raw_sha256'] and size==component['raw_bytes'],(mid,component['name'])
            rows_total+=rows
        print('OK',mid,rows,flush=True)
    print('VERIFIED_MATCHES',len(seen),'OBSERVATION_ROWS',rows_total)
    return dict(matches=len(seen),observation_rows=rows_total)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--manifest',required=True);p.add_argument('--archives',required=True);a=p.parse_args();verify(a.manifest,a.archives)
