"""Visual20 Broker, one to three live Qt workers. No resident external service."""
from pathlib import Path
import sys,time,os,io,base64,zlib,hashlib,json,signal,statistics,math
from PIL import Image
base=Path(__file__).resolve().parent
group,tag=sys.argv[1:]
assert not sys.flags.optimize and group in ('A','B') and tag.isalnum()
root=base/group
sha=lambda data:hashlib.sha256(data).hexdigest()
def check():
    manifest=(root/'SOURCE.sha256').read_bytes()
    assert sha(manifest)==dict(A='48d3f6fb5334346ecd61ca5598e1323cf84a23eafad35718a582c8b6ac1457c7',B='9708cd88a23c98d3ae898cf6c406fe6cfeeeea37b222207351c4930e2577267f')[group]
    for row in manifest.decode().splitlines():
        h,p=row.split(maxsplit=1)
        assert (root/p).resolve().is_relative_to(root) and sha((root/p).read_bytes())==h
    return sha(manifest)
pin=check()
sys.path[:0]=[str(root),str(root/'rc3-broker')]
from broker import Broker
from runtime.resources import capacity
def timeout(*unused):raise TimeoutError()
signal.signal(signal.SIGALRM,timeout);signal.alarm(90)
now=time.monotonic_ns
run=base/(tag+'-workspace')
assert not (base/(tag+'.json')).exists()
b=Broker(run)
live=[]; seen=set()
out=dict(pin=pin,tag=tag,group=group,rows=[],marks=[],budget_bytes=100_000_000,cgroup_path_visible=Path('/sys/fs/cgroup/memory.peak').exists(),whole_cap='NOT_VERIFIED')
def stamp(pid):
    try:return int(Path(f'/proc/{pid}/stat').read_bytes().rsplit(b')',1)[1].split()[19])
    except FileNotFoundError:return None
def readmem(pid):
    p=Path('/proc')/str(pid)
    d={}
    for name in ('smaps_rollup','status'):
        for l in (p/name).read_text().splitlines():
            k=l.partition(':')[0]
            if k in ('Rss','Pss','VmHWM'): d[k]=1024*int(l.split()[1])
    return d
def sample(label):
    own=[os.getpid()]
    for _,ref in live:
        m=b._actors[ref['box_id']].box.metrics()
        assert m['complete'] and m['process_count']==3
        for pid in m['pids']:
            tk=stamp(pid);assert tk is not None
            seen.add((pid,tk))
            own.append(pid)
    assert len(set(own))==len(own)
    mem=[readmem(pid) for pid in own]
    d=dict(step=label,n=len(live),pid_count=len(own),control=mem[0],workers=mem[1:],disk=sum(p.stat().st_blocks*512 for p in run.rglob('*')))
    for k in ['Rss','Pss','VmHWM']:
        d[k]=sum(a[k] for a in mem); d[k+'Workers']=d[k]-mem[0][k]
    out['marks'].append(d)
    assert d['Pss']<200_000_000
    return d
def response(c,action,**kw):
    d,p=c.call(action,**kw)
    assert not d.get('error'),d
    if 'op_id' in kw:
        r=d['receipt']
        assert r['state']=='OBSERVED' and r['op_id']==kw['op_id'] and r['broker_id']==b.id and r['box_id']==d['box_id']
    if 'box_id' in kw:assert (d['box_id'],d['generation'])==(kw['box_id'],kw['generation'])
    return d,p
def crop(c,ref,save=None):
    d,png=response(c,'capture',**ref)
    assert sha(png)==d['sha256']
    with Image.open(io.BytesIO(png)) as i:
        assert i.format=='PNG' and i.size==(1024,640)
        region=i.crop((36,266,988,362)).convert('RGBA').tobytes()
    if save:(base/save).write_bytes(png)
    return sha(region)
def close(c,r,seq):
    d,_=response(c,'destroy',**r,op_id='d'+str(seq))
    assert d['state']=='destroyed' and not (run/r['box_id']).exists() and c.call('observe',**r)[0]=={'error':'unknown_box'}
def launch(i):
    t=now()
    p,c=b.pair()
    d,_=response(c,'provision',op_id='p'+str(i),task='Aether memory '+str(i))
    assert d['generation']==1 and d['state']=='running'
    return c,dict(box_id=d['box_id'],generation=1),(now()-t)/1e6
def ready(c,r,seq):
    response(c,'click',target='entry',op_id='focus'+str(seq),**r)
    assert not (run/r['box_id']/'home/work-note.txt').exists()
def rendercheck(d,r,expect,start):
    f=d['visual'];rc=d['receipt'];raw=zlib.decompress(base64.b64decode(f['data'],validate=True))
    assert f['rect']==[36,266,952,96] and len(raw)==952*96*4 and f['format']=='RGBA8888'
    assert sha(raw)==expect==f['sha256'] and f['action']=='type'
    assert f['box_id']==r['box_id'] and f['generation']==r['generation'] and f['broker_id']==b.id
    assert f['sequence']==rc['sequence'] and f['op_id']==rc['op_id']
    assert start<=rc['started_ns']<=f['rendered_ns']<=rc['finished_ns']<=now()
    assert sha(json.dumps({k:v for k,v in f.items() if k not in ['binding_sha256','data']},sort_keys=True,separators=(',',':')).encode('ascii'))==f['binding_sha256']
    return f['sha256']
data='A3m8q1'
if tag!='ref': refs={(r['n'],r['j']):r['roi'] for r in json.loads((base/'ref.json').read_text())['rows']}
try:
    sample('initial')
    for n in range(1,4):
        cap=capacity(base)
        assert cap['available_memory_bytes']>4_200_000_000 and cap['free_disk_bytes']>2_000_000_000
        c,r,prov=launch(n)
        live.append((c,r))
        sample('ready')
        if n>1:
            assert live[0][0].call('capture',**r)[0]=={'error':'unknown_box'}
            assert c.call('click',**live[0][1],target='button',op_id='foreign'+str(n))[0]=={'error':'unknown_box'}
        ready(c,r,n)
        data='A3m8q1'+str(n)
        for j,char in enumerate(data):
            if j: response(c,'click',target='entry',op_id='rf'+str(j),**r)
            phase=tag=='ref'
            row=dict(n=n,j=j,box_id=r['box_id'],provision_ms=prov)
            if phase:
                response(c,'type',**r,text=char,op_id='t'+str(j))
                row['roi']=crop(c,r)
            else:
                expected=refs[(n,j)]
                t0=now()
                d,_=response(c,'type',**r,text=char,visual=True,op_id='t'+str(j))
                row['roi']=rendercheck(d,r,expected,t0)
                t1=now()
            x,_=response(c,'click',**r,target='button',op_id='s'+str(j))
            assert x['saved_revision']==j+1 and x['dirty']==False
            if not phase:
                row.update(start_ns=t0,rendered_ns=d['visual']['rendered_ns'],verified_ns=t1,save_accepted_ns=x['receipt']['accepted_ns'],save_finished_ns=x['receipt']['finished_ns'])
                assert t1<=row['save_accepted_ns']<=row['save_finished_ns']
                row['dependent_ms']=(row['save_accepted_ns']-t0)/1e6
            f=(run/r['box_id']/'home/work-note.txt').read_bytes()
            assert f==(data[:j+1]+'\n').encode()
            row.update(bytes_sha=sha(f),exact=True)
            out['rows'].append(row)
            sample('saved')
        crop(c,r,(tag+'-last.png') if n==3 else None)
        sample('capture')
        for i in range(12):
            d,_=response(c,'capture',**r)
        m=sample('after12')
        print(tag,n,'PSS',m['Pss'],'RSS',m['Rss'],'HWM sum',m['VmHWM'],flush=True)
    assert len(set(row['roi'] for row in out['rows']))==len(data)+2
    for n,(c,r) in enumerate(reversed(live),1):close(c,r,n)
    assert not list(run.iterdir())
finally:
    out['cleanup']=b.close()
    out['seen']=list(seen)
    out['leftover']=[p for p,t in seen if stamp(p)==t]
    out['clean']=not out['leftover'] and not run.exists() and not out['cleanup']['ledger']['active_entries']
    assert out['clean'] and pin==check()
    signal.alarm(0)
(base/(tag+'.json')).write_text(json.dumps(out,indent=2))
