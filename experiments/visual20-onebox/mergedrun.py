"""One active cooperative app; private stdio client from frozen archive. Only test harness."""
import time,os,sys,hashlib,subprocess,json,math,tempfile,select,statistics
from pathlib import Path
here=Path(__file__).resolve().parent
base=here/'Aether-Visual20-Linux'
src=(here/'merged' if sys.argv[1]=='tuned' else base/'opt/candidate').resolve()
out=here/sys.argv[2];out.mkdir(parents=True,exist_ok=False)
sys.path.insert(0,str(src))
from authority import Authority
sha=lambda b:hashlib.sha256(b).hexdigest()
def pin():
    for l in (src/'SOURCE.sha256').read_text().splitlines():
        h,f=l.split(maxsplit=1);assert sha((src/f).read_bytes())==h
    return sha((src/'SOURCE.sha256').read_bytes())
def pidstat(pid):
    fields=(Path('/proc')/str(pid)/'stat').read_bytes().rsplit(b')',1)[1].split()
    return int(fields[1]),int(fields[19])
def sample(label):
    table={}
    for p in Path('/proc').glob('[0-9]*'):
        try:table[int(p.name)]=pidstat(p.name)
        except (FileNotFoundError,ProcessLookupError):pass
    pids={os.getpid()}
    for _ in range(8):
        extra={pid for pid,(parent,birth) in table.items() if parent in pids}
        if not extra-pids:break
        pids.update(extra)
    rss=pss=hwm=0
    per={}
    for p in sorted(pids):
        d=Path('/proc')/str(p);v={}
        for line in ((d/'smaps_rollup').read_text()+(d/'status').read_text()).splitlines():
            k=line.split(':')[0]
            if k in ('Rss','Pss','VmHWM'):v[k]=1024*int(line.split()[1])
        assert pidstat(p)==table[p]
        rss+=v['Rss'];pss+=v['Pss'];hwm+=v.get('VmHWM',0)
        per[str(p)]=dict(**v,start=table[p][1])
        if p!=os.getpid():seen.add((p,table[p][1]))
    return dict(label=label,pss=pss,rss=rss,sum_individual_highwater=hwm,processes=per)
def stats(a):
    a=sorted(a)
    return dict(n=len(a),median=statistics.median(a),p95=a[math.ceil(.95*len(a))-1],max=max(a),over20=sum(v>20 for v in a))
def emit(w,d):
    w.write(json.dumps(d)+'\n');w.flush()
def read(r):
    assert select.select([r],[],[],12)[0]
    return json.loads(r.readline())
now=time.monotonic_ns
seen=set()
assert not sys.flags.optimize and 1<=int(sys.argv[3])<=30 and 1<=int(sys.argv[5])<=114 and sys.argv[4] in ('roi','png') and sys.argv[1] in ('tuned','original')
s={'source':pin(),'samples':[],'starts':[]}
for trial in range(int(sys.argv[3])):
    dst=out/str(trial);dst.mkdir()
    with tempfile.TemporaryDirectory(dir=dst) as tmp:
        a=Authority(Path(tmp)/'fleet')
        jr,jw=os.pipe();rr,rw=os.pipe()
        w,r=os.fdopen(jw,'w'),os.fdopen(rr)
        child=None
        try:
            t=now();e=a.issue('A');provision=(now()-t)/1e6
            try:
                child=subprocess.Popen([sys.executable,'-I','-B',str(base/'measure'/('fastclient.py' if sys.argv[1]=='tuned' else 'loop.py')),'child',str(src),str(jr),str(rw),str(dst),sys.argv[4]],stdin=e.stdin,stdout=e.stdout,pass_fds=(jr,rw),env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'})
            finally:os.close(jr);os.close(rw);e.close()
            g=read(r);assert g['seat']=='A' and g['broker']==a.broker.id and g['pid']==child.pid
            s['starts'].append(dict(provision=provision,initial=g,cold_ms=(g['cold']['verified']-g['cold']['t0'])/1e6))
            box=g['grant']['box_id']
            s['samples'].append(sample('cold-'+str(trial)))
            assert len(s['samples'][-1]['processes'])==5
            text='seat-A-';slider=saves=0
            with (dst/'events.jsonl').open('x') as report:
                for i in range(int(sys.argv[5])):
                    role=('click','type','drag')[i%3]
                    payload={'click':{'target':'button'},'type':{'text':chr(97+7*i%26)},'drag':{'duration_ms':120,'value':87 if slider<50 else 12}}[role]
                    emit(w,dict(op='prepare',i=i,role=role));assert read(r)['ok']
                    task=dict(i=i,op=role,payload=payload,release=now())
                    emit(w,task);row=read(r); t=row['t']; rc=row['receipt'];nr=row['next_receipt'];ev=row['events'][-1]['time_ns']
                    assert task==row['a'] and rc['box_id']==nr['box_id']==box
                    assert t['t0']<=t['tx']<=rc['accepted_ns']<=rc['started_ns']<=ev<=rc['finished_ns']<=t['rx']<=t['frame_rx']<=t['verified_ready']<=t['next_tx']<=t['next_sent']<=t['next_rx']
                    assert t['next_tx']<=nr['accepted_ns']<=nr['started_ns']<=row['next_events'][0]['time_ns']<=nr['finished_ns']<=t['next_rx']
                    assert row['next_command']=={'target':'button' if role=='type' else 'entry'}
                    if role=='type':text+=payload['text']
                    if role=='drag':slider=payload['value']
                    else:saves+=1
                    assert row['next_state']['text']==text and row['next_state']['saved_revision']==saves and row['next_state']['slider']==slider
                    note=(a.broker.root/box/'home/work-note.txt').read_bytes()
                    assert note==(text+'\n').encode()
                    row.update(note_sha=sha(note),total=(t['next_sent']-t['t0'])/1e6,effect=(t['next_sent']-ev)/1e6,next_app=(row['next_events'][0]['time_ns']-t['t0'])/1e6)
                    emit(report,row)
                    if i%6==0 or i+1==int(sys.argv[5]):s['samples'].append(sample(f'{trial}-{i}'))
        finally:
            if child:
                if child.poll() is None:emit(w,{'op':'quit'})
                w.close();r.close();child.wait(8)
            cleanup=a.close();assert not cleanup['profiles'] and not cleanup['ledger']['active_entries'] and child.returncode==0
            s.setdefault('cleanup',[]).append(cleanup)
    print(trial,s['starts'][-1]['cold_ms'],flush=True)
s['remaining']=[]
for pid,birth in seen:
    try:
        if pidstat(pid)[1]==birth:s['remaining'].append(pid)
    except FileNotFoundError:pass
assert not s['remaining'] and s['source']==pin()
s['seen']=len(seen)
s['memory']={k:max(r[k] for r in s['samples']) for k in ('pss','rss','sum_individual_highwater')}
s['results']={}
for role in ('click','type','drag'):
    selected=[d for path in sorted(out.glob('*/events.jsonl')) for l in path.read_text().splitlines() if (d:=json.loads(l))['a']['op']==role]
    if selected:s['results'][role]={k:stats([d[k] for d in selected]) for k in ('total','effect','next_app')}
s['cold']=stats([d['cold_ms'] for d in s['starts']])
s['provision']=stats([d['provision'] for d in s['starts']])
print(s['memory'],s['results'],s['cold'],s['provision'])
(out/'summary.json').write_text(json.dumps(s,indent=2))
