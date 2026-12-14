"""Measure 100 real Fleet.create calls, retaining all profiles in 'created'; no worker, start, or graphics."""
from pathlib import Path
import os,time,resource,sys,json,hashlib,signal,math,statistics,datetime
base=Path(__file__).resolve().parent
src=base/'Aether-Visual20-Linux/opt/candidate'
pin='48d3f6fb5334346ecd61ca5598e1323cf84a23eafad35718a582c8b6ac1457c7'
sha=lambda b:hashlib.sha256(b).hexdigest()
assert not sys.flags.optimize
def verify():
    assert sha((src/'SOURCE.sha256').read_bytes())==pin
    for line in (src/'SOURCE.sha256').read_text().splitlines():
        h,f=line.split(maxsplit=1)
        assert (src/f).resolve().is_relative_to(src) and sha((src/f).read_bytes())==h
verify()
sys.path.insert(0,str(src))
from runtime import Fleet, StaleLease
from runtime.resources import capacity
now=time.monotonic_ns
run=base/'cold'
run.mkdir(mode=0o700)
def sample(tag):
    mem={k:int(line.split()[1])*1024 for line in Path('/proc/self/smaps_rollup').read_text().splitlines() if (k:=line.split(':')[0]) in ('Pss','Rss')}
    obj=list(f.root.rglob('*'))
    return dict(tag=tag,pss_bytes=mem['Pss'],rss_bytes=mem['Rss'],fds=len(os.listdir('/proc/self/fd'))-1,profiles=len(list(f.root.iterdir())),directories=sum(p.is_dir() for p in obj),files=sum(p.is_file() for p in obj),allocated_profile_bytes=sum(p.stat().st_blocks*512 for p in obj),file_payload_bytes=sum(p.stat().st_size for p in obj if p.is_file()),fleet_slots=len(f._items),running_children=len(f._admission._entries))
def latency(v):
    a=sorted(v);return dict(p50=a[math.ceil(len(a)*.5)-1],p95=a[math.ceil(len(a)*.95)-1],sum=sum(a),max=a[-1])
def timeout(*args):raise TimeoutError()
signal.signal(signal.SIGALRM,timeout);signal.alarm(60)
out=dict(time=datetime.datetime.now(datetime.timezone.utc).isoformat(),manifest=pin,probe_sha256=sha(Path(__file__).read_bytes()),runs=[])
for j in range(3):
    pre=capacity(run)
    assert pre['free_disk_bytes']>2048*2**20 and pre['available_memory_bytes']>4200*2**20
    f=Fleet(run/('profiles-%d'%j),isolation='offline')
    rec=dict(capacity=pre,baseline=sample('initial'),rows=[])
    active=[]; start=time.process_time_ns()
    try:
        for i in range(1,101):
            owner='Bench-%03d'%i
            t=now()
            bx=f.create(owner,'notes-%03d'%i)
            elapsed=(now()-t)/1e6
            active.append(bx)
            rec['rows'].append(dict(i=i,id=bx.id,create_ms=elapsed))
        rec['create_cpu_s']=(time.process_time_ns()-start)/1e9
        rec['resident']=sample('retained')
        assert rec['resident']['profiles']==100 and rec['resident']['fleet_slots']==100
        assert rec['resident']['running_children']==0
        assert rec['resident']['pss_bytes']<256*2**20
        assert len({bx.id for bx in active})==100
        for i,bx in enumerate(active,1):
            assert (bx.path/'.aether').read_text()==bx.id
            d=json.loads((bx.path/'state.json').read_text())
            assert (d['box_id'],d['owner'],d['generation'],d['state'],d['pids'])==(bx.id,'Bench-%03d'%i,0,'created',[])
            allowed=f.attach(bx.id,bx.owner,generation=0)
            assert allowed.id==bx.id and allowed.state=='created'
            try:f.attach(bx.id,'wrong-owner',generation=0)
            except StaleLease:pass
            else:raise AssertionError('wrong owner')
        rec['marker_state_owner_checks']=100
        before=[]
        for _ in range(20):
            t=now();v=f.list();before.append((now()-t)/1e6);assert len(v)==100
        rec['list_ms_active']=latency(before)
    finally:
        for bx,row in zip(reversed(active),reversed(rec['rows'])):
            t=now();bx.destroy();row['destroy_ms']=(now()-t)/1e6
            try:f.attach(bx.id,bx.owner)
            except KeyError:pass
            else:raise AssertionError('destroyed handle accepted')
        rec['destroyed']=sample('destroyed')
        after=[]
        for _ in range(20):
            t=now();v=f.list();after.append((now()-t)/1e6);assert not v
        rec['list_ms_destroyed']=latency(after)
        assert not list(f.root.iterdir())
        f.close();f.root.rmdir()
    for key in ('create_ms','destroy_ms'):
        values=[x[key] for x in rec['rows']]
        rec[key]={k:latency(v) for k,v in [('all',values),('first20',values[:20]),('last20',values[-20:])]}
    out['runs'].append(rec)
    print(j,rec['resident'],rec['create_ms'],flush=True)
verify();out['source_reverified']=True
(run/'result.json').write_text(json.dumps(out,indent=2)+'\n')
