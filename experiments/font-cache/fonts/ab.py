"""A/B: provision directly vs preseed a private copy of fresh system font metadata.
Place this file under fonts/ alongside ../Aether-Visual20-Linux. No product source edits.
"""
import os,sys,hashlib,time,json,re,signal,math,io,statistics
from pathlib import Path
from PIL import Image
here=Path(__file__).resolve().parent
src=here.parent/'Aether-Visual20-Linux/opt/candidate'
pin='48d3f6fb5334346ecd61ca5598e1323cf84a23eafad35718a582c8b6ac1457c7'
sha=lambda b:hashlib.sha256(b).hexdigest()
def verify():
    assert sha((src/'SOURCE.sha256').read_bytes())==pin
    for l in (src/'SOURCE.sha256').read_text().splitlines():
        h,p=l.split(maxsplit=1)
        assert (src/p).resolve().is_relative_to(src) and sha((src/p).read_bytes())==h
assert not sys.flags.optimize
verify()
sys.path[:0]=[str(src),str(src/'rc3-broker')]
from broker import Broker
from runtime.resources import capacity
now=time.monotonic_ns
def timeout(*args): raise TimeoutError()
signal.signal(signal.SIGALRM,timeout);signal.alarm(90)
run=here/'work'
b=Broker(run);_,cli=b.pair()
seed={};seen=set()
def checkroot():
    c=capacity(here)
    assert c['available_memory_bytes']>4200*2**20 and c['free_disk_bytes']>2048*2**20
    assert not b._actors and not b._ledger._entries and not list(run.iterdir())
def call(name,**args):
    d,p=cli.call(name,**args);assert not d.get('error'),d.get('error')
    if 'op_id' in args:assert d['receipt']['state']=='OBSERVED'
    return d,p
def identity(pid):
    try:return int(Path('/proc/%d/stat'%pid).read_bytes().rsplit(b')',1)[1].split()[19])
    except FileNotFoundError:return None
def capture(ref):
    d,raw=call('capture',**ref)
    assert sha(raw)==d['sha256']
    with Image.open(io.BytesIO(raw)) as im:
        assert im.size==(1024,640)
        return [sha(im.crop(rect).tobytes()) for rect in ((36,266,725,362),(36,510,950,582))]
def allocated(x):return sum(p.stat().st_blocks*512 for p in x.rglob('*'))
def fontpath(x):return x/'home/.cache/fontconfig'
def getseed(x,box):
    cache={}
    for p in sorted(fontpath(x).iterdir()):
        if not re.fullmatch('[0-9a-f]{32}-le64.cache-9',p.name):continue
        assert p.is_file() and not p.is_symlink() and p.stat().st_size<1024*1024
        data=p.read_bytes()
        assert b'/home/' not in data and b'/workspace/' not in data and box.encode() not in data
        if b'/usr/share/fonts' in data or b'/usr/local/share/fonts' in data:
            cache[p.name]=data
    assert cache and sum(map(len,cache.values()))<2*1024*1024
    return cache
def metrics(box):
    s=b._actors[box].box.metrics()
    assert s['complete'] and s['process_count']==3 and s['pss_bytes']<256*2**20
    for pid in s['pids']:
        t=identity(pid);assert t is not None;seen.add((pid,t))
    return {k:s[k] for k in ['pss_bytes','rss_bytes','cpu_seconds']}
def destroy(x,i):
    d,_=call('destroy',op_id='d'+str(i),box_id=x,generation=1)
    assert d['state']=='destroyed' and not (run/x).exists()
def summary(v):
    a=sorted(v)
    return dict(n=len(a),median=statistics.median(a),p95=a[math.ceil(.95*len(a))-1],mean=statistics.mean(a))
rec=dict(probe=sha(Path(__file__).read_bytes()),source_manifest=pin,rows=[])
try:
    checkroot()
    t=now()
    d,_=call('provision',task='Pure font warmup',op_id='seed')
    x=d['box_id']
    assert not (run/x/'home/work-note.txt').exists()
    seed=getseed(run/x,x)
    rec.update(seed_metadata_bytes=sum(map(len,seed.values())),seed_files_sha256={k:sha(v) for k,v in seed.items()},seed_metrics=metrics(x),seed_generation_ms=(now()-t)/1e6)
    destroy(x,0)
    original=b._fleet.create
    def wrapped(*args,**kwargs):
        box=original(*args,**kwargs)
        if group=='B':
            t=now();dest=fontpath(box.path);dest.mkdir(mode=0o700,parents=True,exist_ok=False)
            for name,data in seed.items():
                with (dest/name).open('xb') as f:f.write(data)
            rec['rows'][-1]['copy_private_ms']=(now()-t)/1e6
        return box
    # Test-only adapter runs after the real Fleet.create and before the stock broker starts the app.
    b._fleet.create=wrapped
    for i,group in enumerate('ABBA'*6,1):
        checkroot();row=dict(i=i,group=group);rec['rows'].append(row)
        t=now()
        d,_=call('provision',task='Font probe',op_id='p'+str(i))
        row['provision_ms']=(now()-t)/1e6
        x=d['box_id'];ref=dict(box_id=x,generation=1);p=run/x
        row.update(box_id=x,metrics=metrics(x),cache_disk=allocated(fontpath(p)),profile_disk=allocated(p),seed_matches=sum(1 for k,v in seed.items() if (fontpath(p)/k).read_bytes()==v))
        before=capture(ref)
        assert not (p/'home/work-note.txt').exists()
        call('click',target='entry',op_id='f'+str(i),**ref)
        msg='Font test 0123'
        call('type',text=msg,op_id='t'+str(i),**ref)
        d,_=call('click',target='button',op_id='s'+str(i),**ref)
        assert d['saved_revision']==1 and not d['dirty']
        assert (p/'home/work-note.txt').read_bytes()==(msg+'\n').encode()
        after=capture(ref)
        assert all(a!=z for a,z in zip(before,after))
        row.update(before=before,after=after,exact_bytes=True)
        destroy(x,i)
        print(i,group,round(row['provision_ms'],2),row['seed_matches'],flush=True)
    checkroot()
finally:
    rec['cleanup']=b.close()
    rec['pids_seen']=len(seen)
    rec['remaining_pids']=[p for p,t in seen if identity(p)==t]
    rec['profiles_gone']=not run.exists()
    assert not rec['remaining_pids'] and not run.exists()
    verify()
rec['unique_before_roi_pairs']=len(set(tuple(r['before']) for r in rec['rows']))
rec['unique_after_roi_pairs']=len(set(tuple(r['after']) for r in rec['rows']))
for group in ['A','B']:
    rows=[r for r in rec['rows'] if r['group']==group]
    rec[group]={k:summary([r[k] for r in rows]) for k in ('profile_disk','cache_disk','provision_ms')}
    rec[group].update({k:summary([r['metrics'][k] for r in rows]) for k in ('cpu_seconds','pss_bytes')})
rec['B']['copy_private_ms']=summary([r['copy_private_ms'] for r in rec['rows'] if r['group']=='B'])
(here/'ab.json').write_text(json.dumps(rec,indent=2)+'\n')
print({k:v for k,v in rec.items() if k not in ('rows','seed_files_sha256','cleanup')})
