"""Offline Aether Visual20 scale probe, run beside extracted Aether-Visual20-Linux.
Linux only. Does not mutate product code, disable safety checks, change host limits or emulate another backend.
Usage: /usr/bin/python3 -I -B bench.py cycle 100 1024 [tag]
"""
import os,sys,json,hashlib,time,shutil,resource,io,math,signal,traceback,platform
from pathlib import Path
from datetime import datetime,timezone
from PIL import Image
base=Path(__file__).resolve().parent
src=base/'Aether-Visual20-Linux/opt/candidate'
sha=lambda b:hashlib.sha256(b).hexdigest()
pin='48d3f6fb5334346ecd61ca5598e1323cf84a23eafad35718a582c8b6ac1457c7'
def verify_source():
    assert sha((src/'SOURCE.sha256').read_bytes())==pin
    for l in (src/'SOURCE.sha256').read_text().splitlines():
        digest,name=l.split(maxsplit=1)
        p=(src/name).resolve()
        assert p.is_relative_to(src) and sha(p.read_bytes())==digest
verify_source()
sys.path[:0]=[str(src),str(src/'rc3-broker')]
from broker import Broker
from runtime.resources import capacity
mode,n,softcap=sys.argv[1],int(sys.argv[2]),int(sys.argv[3])
assert 1<=n<=100 and mode in ('cycle','retained') and 250<=softcap<=3072 and not sys.flags.optimize
tag=sys.argv[4] if len(sys.argv)>4 else mode
assert tag.replace('-','').isalnum()
run=base/tag
run.mkdir(mode=0o700,exist_ok=False)
work=run/'profiles'
def cpu():
    a=resource.getrusage(resource.RUSAGE_SELF)
    b=resource.getrusage(resource.RUSAGE_CHILDREN)
    return [a.ru_utime+a.ru_stime,b.ru_utime+b.ru_stime]
def parse_stat(d):
    p=(d/'stat').read_bytes().rsplit(b')',1)[1].split()
    return int(p[3]),int(p[19]),(int(p[11])+int(p[12]))/os.sysconf('SC_CLK_TCK'),p[0].decode()
def rss(d):
    return {k: int(line.split()[1])*1024 for line in (d/'smaps_rollup').read_text().splitlines() if (k:=line.split(':')[0]) in ('Rss','Pss')}
def pidgone(pid,t):
    try:
        return parse_stat(Path('/proc')/str(pid))[1]!=t
    except FileNotFoundError:
        return True
now=time.monotonic_ns
M=1<<20
rows=[];seen=set();live={};owner={};stops=[];marks=[]
def snapshot(label):
    started=now()
    leaders={b._actors[x].app.pid:x for x in live}
    matches={}; pss=rssb=0; child_cpu=0; fd=0; fdm=True
    for path in Path('/proc').glob('[0-9]*'):
        try:
            sid,stamp,used,state=parse_stat(path)
            if sid not in leaders:continue
            assert state!='Z'
            mem=rss(path)
            try: fd+=len(list((path/'fd').iterdir()))
            except OSError: fdm=False
            assert parse_stat(path)[1]==stamp
            pid=int(path.name)
            pss+=mem['Pss'];rssb+=mem['Rss'];child_cpu+=used
            seen.add((pid,stamp))
            matches.setdefault(sid,[]).append([pid,stamp])
        except FileNotFoundError:continue
    assert set(matches)==set(leaders)
    ctrl=rss(Path('/proc/self'))
    disk=sum(p.stat().st_blocks*512 for p in work.rglob('*')) if work.exists() else 0
    rec=dict(label=label,active=len(live),active_actors=len(b._actors),entries=len(b._ledger._entries),retired=len(b._ledger._retired),fleet_slots=len(b._fleet._items),worker_pids=sum(map(len,matches.values())),worker_pss_bytes=pss,worker_rss_bytes=rssb,worker_fds=fd if fdm else None,worker_cpu_s=child_cpu,controller_pss_bytes=ctrl['Pss'],controller_rss_bytes=ctrl['Rss'],controller_fds=len(os.listdir('/proc/self/fd'))-1,ctrl_threads=len(os.listdir('/proc/self/task')),total_pss_bytes=pss+ctrl['Pss'],total_rss_bytes=rssb+ctrl['Rss'],allocated_profile_bytes=disk,capacity=capacity(run),cpu=cpu(),sample_ms=(now()-started)/1e6)
    assert rec['active_actors']==rec['active']==rec['entries']
    marks.append(rec)
    print(label,len(live),round((pss+ctrl['Pss'])/M,2),'MiB PSS',round(rssb/M,2),'MiB worker RSS',flush=True)
    return rec
def check_host():
    c=capacity(run)
    if c['available_memory_bytes'] is None or c['available_memory_bytes']<4200*M or c['free_disk_bytes']<2048*M or (c['available_pids'] is not None and c['available_pids']<40) or (c['available_fds'] is not None and c['available_fds']<128):
        return 'headroom'
    if marks[-1]['total_pss_bytes']>(softcap-100)*M:
        return 'benchmark_pss_guard'
def call(cmd,**kw):
    t=now()
    d,p=cli.call(cmd,**kw)
    elapsed=(now()-t)/1e6
    if 'error' in d:raise RuntimeError((cmd,d.get('error'),d.get('reasons')))
    if 'op_id' in kw:
        rc=d['receipt']
        assert rc['state']=='OBSERVED' and rc['broker_id']==b.id and rc['op_id']==kw['op_id'] and rc['box_id']==d['box_id']
    if 'box_id' in kw:assert (kw['box_id'],kw['generation'])==(d['box_id'],d['generation'])
    return d,p,elapsed
def capture(ref):
    d,raw,ms=call('capture',**ref)
    assert d['sha256']==sha(raw)
    with Image.open(io.BytesIO(raw)) as im:
        assert im.size==(1024,640) and im.format=='PNG'
        rgba=im.convert('RGBA')
    return raw,ms,rgba
def remove(x):
    r=live[x]; ref={'box_id':x,'generation':1}
    d,_,r['destroy_ms']=call('destroy',**ref,op_id='d'+str(r['i']))
    assert d['state']=='destroyed' and not (work/x).exists()
    gone=cli.call('observe',**ref)[0]
    assert gone=={'error':'unknown_box'}
    del live[x]
    r['gone_and_handle_rejected']=True
def saved(x):
    expected=('book-%03d'%live[x]['i']+'\n').encode()
    assert (work/x/'home/work-note.txt').read_bytes()==expected
def perform(i):
    pre=check_host()
    if pre:stops.append(pre);return False
    t=now()
    d,_=cli.call('provision',task='Benchmark %03d'%i,op_id='p'+str(i))
    t1=now()
    if 'error' in d:
        stops.append({k:d[k] for k in ('error','reasons','receipt') if k in d})
        return False
    x=d['box_id']; ref={'box_id':x,'generation':1}
    assert x not in owner and d['state']=='running' and d['generation']==1 and d['receipt']['state']=='OBSERVED' and d['receipt']['broker_id']==b.id
    owner[x]=i
    r=dict(i=i,box_id=x,provision_ms=(t1-t)/1e6,provision_receipt=d['receipt'])
    rows.append(r);live[x]=r
    assert len(live)==len(b._actors)==len(b._ledger._entries)
    initial,r['initial_png_ms'],before=capture(ref)
    t2=now()
    assert not (work/x/'home/work-note.txt').exists()
    _,_,r['focus_ms']=call('click',**ref,op_id='f'+str(i),target='entry')
    msg='book-%03d'%i
    typed,_,r['type_ms']=call('type',**ref,op_id='t'+str(i),text=msg)
    assert typed['text']==msg and typed['dirty'] is True
    assert not (work/x/'home/work-note.txt').exists()
    d,_,r['save_ms']=call('click',**ref,op_id='s'+str(i),target='button')
    assert d['saved_revision']==1 and d['dirty'] is False
    saved(x)
    t3=now()
    raw,r['saved_png_ms'],after=capture(ref)
    for roi in [(36,266,725,362),(36,510,950,582)]:
        assert before.crop(roi).tobytes()!=after.crop(roi).tobytes()
    r.update(check_ms=(t3-t2)/1e6,total_to_verified_ms=(now()-t)/1e6,before_sha=sha(initial),after_sha=sha(raw),file_sha=sha((work/x/'home/work-note.txt').read_bytes()))
    if i in (1,10,25,50,75,n):
        (run/('%03d-before.png'%i)).write_bytes(initial)
        (run/('%03d-after.png'%i)).write_bytes(raw)
    if mode=='cycle' or i<6 or i%5==0 or i==n or (marks and marks[-1]['total_pss_bytes']>(softcap-240)*M):
        rec=snapshot('ready_%03d'%i)
        r['pss_at_checkpoint_bytes']=rec['total_pss_bytes']
    if mode=='cycle':
        remove(x)
        if i in (1,10,25,50,75,n):snapshot('idle_%03d'%i)
    return True
def stats(values):
    if not values:return {}
    a=sorted(values)
    return dict(n=len(a),mean=sum(a)/len(a),p50=a[math.ceil(.5*len(a))-1],p95=a[math.ceil(.95*len(a))-1],min=a[0],max=a[-1])
def timeout(*args):raise TimeoutError("scale probe timeout")
signal.signal(signal.SIGALRM,timeout)
signal.alarm(320)
env=dict(now_utc=datetime.now(timezone.utc).isoformat(),kernel=platform.release(),logical_cores=len(os.sched_getaffinity(0)),nproc=resource.getrlimit(resource.RLIMIT_NPROC),nofile=resource.getrlimit(resource.RLIMIT_NOFILE),capacity=capacity(run),softcap_mib=softcap,manifest=pin,probe_sha256=sha(Path(__file__).read_bytes()),requested=n,mode=mode)
b=Broker(work)
_,cli=b.pair()
env['advisory']=b.status()
snapshot('start')
error=None
tic=now();ct=cpu()
try:
    for i in range(1,n+1):
        if not perform(i):break
    elapsed=(now()-tic)/1e9
    snapshot('after_series')
    if live:
        for x,r in live.items():
            d,_,ms=call('observe',box_id=x,generation=1)
            assert d['text']=='book-%03d'%r['i'] and d['saved_revision']==1
            saved(x)
            r['recheck_live_ms']=ms
        snapshot('verified_live')
        time.sleep(1)
        snapshot('idle_1s_later')
    for x in reversed(list(live)):remove(x)
    assert not list(work.iterdir())
except BaseException:
    error=traceback.format_exc()
    print(error,flush=True)
finally:
    signal.alarm(0)
    cleanup=b.close()
    end=now()
    gone=[(pid,t) for pid,t in sorted(seen) if not pidgone(pid,t)]
    if not error:snapshot('closed')
    verify_source()
    cpu_end=cpu()
    report=dict(environment=env,stats={},marks=marks,rows=rows,stops=stops,exception=error,cleanup=cleanup,profile_root_gone=not work.exists(),observed_pid_start_ticks=sorted(seen),remaining_identities=gone,series_elapsed_s=locals().get('elapsed'),including_verification_and_cleanup_s=(end-tic)/1e9,controller_cpu_s=cpu_end[0]-ct[0],reaped_child_cpu_s=cpu_end[1]-ct[1],source_reverified=True,fully_verified=sum(bool(r.get("gone_and_handle_rejected") and r.get("after_sha")) for r in rows))
    for key in ('provision_ms','total_to_verified_ms','initial_png_ms','focus_ms','type_ms','save_ms','check_ms','saved_png_ms','destroy_ms','recheck_live_ms'):
        v=[r[key] for r in rows if key in r]
        report['stats'][key]={k:stats(z) for k,z in [('all',v),('first20',v[:20]),('last20',v[-20:]),('first10',v[:10]),('last10',v[-10:])]}
    (run/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    print('verification',report['fully_verified'],'stops',stops,'remaining',gone,report['stats']['provision_ms'],flush=True)
    assert not error and not gone and not work.exists()
