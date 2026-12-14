"""Run from unpacked directory; no network, privileges, GUI display or persistent service."""
import sys,os,json,time,subprocess,tempfile,shutil,signal,hashlib,select
from pathlib import Path
from contextlib import ExitStack
assert not sys.flags.optimize
here=Path(__file__).resolve().parent
out=Path(sys.argv[1]).resolve();out.mkdir(mode=0o700)
holds=int(sys.argv[2]);pairs=int(sys.argv[3]);n=holds+pairs+1
assert 1<=holds<=100 and 1<=pairs<=100 and n<=128
gap=int(sys.argv[4]);assert gap in (0,2000000) and pairs%2==0
now=time.monotonic_ns
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def mem(pid):
 d=Path('/proc')/str(pid);res={}
 for line in ((d/'smaps_rollup').read_text()+(d/'status').read_text()).splitlines():
  key=line.split(':')[0]
  if key in ('Rss','Pss','VmHWM','Private_Dirty','Private_Clean'):res[key]=int(line.split()[1])*1024
 return res
def get(p):
 assert select.select([p.stdout],[],[],10)[0]
 b=p.stdout.readline()
 assert b,(p.pid,p.poll())
 return b.decode().strip()
def put(p,*x):p.stdin.write((' '.join(map(str,x))+'\n').encode());p.stdin.flush()
def spawn(root,cmd,passfds):
 return subprocess.Popen(cmd,cwd=root,pass_fds=passfds,stdin=subprocess.PIPE,stdout=subprocess.PIPE,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','XDG_RUNTIME_DIR':str(root)})
def run(cal):
 with tempfile.TemporaryDirectory(dir=out) as folder:
  root=Path(folder);root.chmod(0o700);a=[];b=[];procs={};samples=[]
  def snap(label):
   vals={k:mem(v.pid) for k,v in procs.items()};vals['driver']=mem(os.getpid())
   samples.append(dict(phase=label,mem=vals,at=now()))
  for i in (1,2):
   path=root/f'frame-{i}'
   with path.open('xb') as f:f.truncate(1024*640*4)
   rr,rw=os.pipe();sr,sw=os.pipe()
   a.append((rr,sw,os.open(path,os.O_RDWR)));b.append((rw,sr,os.open(path,os.O_RDONLY)))
   path.unlink()
  try:
   t=now()
   cmd=['/usr/bin/python3','-IB',str(here/'dual.py'),str(root),*(','.join(map(str,ch)) for ch in a)]
   if cal:cmd.append(str(n))
   app=procs['app']=spawn(root,cmd,[f for ch in a for f in ch])
   for ch in a:
    for f in ch:os.close(f)
   hello=json.loads(get(app));cold=now()-t;assert hello['pid']==app.pid
   if cal:
    text=app.stdout.read()
    assert app.wait(8)==0 and len(text.splitlines())==n*10
    (out/'oracle.txt').write_bytes(text)
    for ch in b:
     for f in ch:os.close(f)
    return
   snap('app');put(app,'pool');assert get(app)=='pooled';snap('pooled')
   shutil.copy(out/'oracle.txt',root/'oracle.txt')
   for i,ch in enumerate(b,1):
    p=procs[str(i)]=spawn(root,[str(here/'peer'),str(i),*map(str,ch),str(n)],ch)
    for f in ch:os.close(f)
    assert get(p)==f'ready {p.pid}'
    snap('client'+str(i))
   A,B=procs['1'],procs['2']
   clock=[]
   for g in range(1,n+1):
    if g<=holds:
     put(A,1,0)
     st,t=get(A).split();assert st=='held'
     put(B,0,0); clock.append(dict(g=g,hold=int(t)))
    else:
     at=now()+3000000
     # A and B are requested at 'at'. Alternate the first eligibility slot.
     # Admission delay is NOT subtracted from common-request latencies.
     step=gap if g<=holds+pairs else 0
     ta,tb=(at,at+step) if (g-holds)%2 else (at+step,at)
     put(A,0,ta);put(B,0,tb);clock.append(dict(g=g,paired=at,release=[ta,tb]))
    assert get(B)==f'done {g}' and get(A)==f'done {g}'
    snap(f'both-{g}')
    assert all((root/f'doc-{i}-{g}.txt').read_bytes()==f'lane-{i}-{g:03d}\n'.encode() for i in (1,2))
    put(A,1);assert get(A)==f'closed {g}'
    assert not (root/f'doc-1-{g}.txt').exists() and (root/f'doc-2-{g}.txt').read_bytes()==f'lane-2-{g:03d}\n'.encode()
    put(B,1);assert get(B)==f'closed {g}'
    if g<n:snap(f'closed-{g}')
   assert A.wait(8)==B.wait(8)==0
   assert not list(root.glob('doc-*.txt'))
   summary=json.loads(get(app));assert summary=={'writes':[n,n],'closed':True} and app.wait(8)==0
   for f in list(root.glob('*.saved'))+list(root.glob('*.trace'))+list(root.glob('*.bgra')):shutil.copy(f,out/f.name)
   data=dict(pids={k:v.pid for k,v in procs.items()},driver=os.getpid(),hello=hello,cold_app_ready_ms=cold/1e6,holds=holds,pairs=pairs,clock=clock,gap_ns=gap,memory=samples,peer_bin=digest(here/'peer'),complete=summary,source={p.name:digest(p)for p in (here/'dual.py',here/'peer.c',here/'run.py')})
   (out/'trial.json').write_text(json.dumps(data,indent=2))
   print('complete',data['pids'],summary,cold/1e6)
  finally:
   for v in procs.values():
    if v.poll() is None:v.terminate();v.wait(timeout=5)
  assert all(v.returncode==0 for v in procs.values())
run(True)
run(False)

