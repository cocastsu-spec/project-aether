"""Install only explicitly pinned public candidate paths into a new directory."""
from pathlib import Path
import hashlib,json,sys,platform,subprocess,datetime
PIN='48d3f6fb5334346ecd61ca5598e1323cf84a23eafad35718a582c8b6ac1457c7'
def check(v,why):
    if not v:raise RuntimeError(why)
def sha(v):return hashlib.sha256(v).hexdigest()
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def verify(root):
    manifest=(root/'SOURCE.sha256').read_bytes()
    check(sha(manifest)==PIN,'unexpected candidate')
    files={'SOURCE.sha256':manifest}
    for line in manifest.decode().splitlines():
        h,name=line.split()
        raw=(root/name).read_bytes()
        check(sha(raw)==h,'wrong source '+name)
        files[name]=raw
    return files
def provenance():
    return dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),os=platform.system(),kernel=platform.release(),
        python=platform.python_version(),machine=platform.machine(),commit_sha=None,
        reason='Supplied candidate is a source manifest snapshot, no Git history supplied.',
        source_sha256=PIN,launcher='offline Qt via unshare+bwrap',desktop=False,public_network=False)
if __name__=='__main__':
    root,dest=map(lambda p:Path(p).resolve(),sys.argv[1:3])
    entries=verify(root);dest.mkdir(exist_ok=False,mode=0o700)
    for name,raw in entries.items():
        p=dest/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    check(verify(dest)==entries,'copy');print(PIN,len(entries)-1)
