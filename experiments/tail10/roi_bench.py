"""Controlled single-client full-frame check; data sent only after matched pixel digest."""
import resource,sys,os,json,time,hashlib,mmap,subprocess,tempfile,math,statistics,platform
from pathlib import Path
assert not sys.flags.optimize
here=Path(__file__).resolve().parent
out=Path(sys.argv[1]);out.mkdir(mode=0o700)
N=100
assert len(sys.argv)==2
CHUNK=16384
def fullverify(frame,blocks):
 return all(frame[j*CHUNK:(j+1)*CHUNK]==part for j,part in enumerate(blocks)) and len(blocks)*CHUNK==len(frame)
base_oracle=json.loads((here/'original_hashes.json').read_text())
# Dictionary is strictly a verification oracle, never used to generate application pixels.
def index(frame,tiles):
 blocks=[]
 for j in range(0,rawsize,CHUNK):
  data=frame[j:j+CHUNK]
  if data not in tiles: tiles[data]=len(tiles)
  blocks.append(tiles[data])
 return blocks
assert 4<=N<=100
now=time.monotonic_ns
rawsize=1024*640*4
def sha(b):return hashlib.sha256(b).hexdigest()
def mem(pid):
 d=Path('/proc')/str(pid);r={}
 for row in ((d/'smaps_rollup').read_text()+(d/'status').read_text()).splitlines():
  f=row.split(':')[0]
  if f in ('Rss','Pss','VmHWM','Private_Clean','Private_Dirty'):r[f]=int(row.split()[1])*1024
 r['private']=r['Private_Clean']+r['Private_Dirty']
 return r
def metric(x,cap=10):
 a=sorted(x);return dict(n=len(a),p50=statistics.median(a),p95=a[math.ceil(.95*len(a))-1],maximum=a[-1],misses=sum(y>cap for y in a))
bands=((100,171),(198,279),(484,560))
def verify_bands(frame,reg):
 if reg is None:return sha(frame)
 assert tuple(map(tuple,reg))==bands
 h=hashlib.sha256()
 for a,b in bands:h.update(memoryview(frame)[4096*a:4096*b])
 return h.hexdigest()
def trial(tag,oracle,mode):
 calibrate=oracle is None
 rows=[];memory=[];ref={};negative=[];tiles={}
 with tempfile.TemporaryDirectory(dir=out) as rootname:
  root=Path(rootname).resolve()
  with (root/'frame').open('w+b') as f:
   f.truncate(rawsize)
   frame=mmap.mmap(f.fileno(),rawsize,access=mmap.ACCESS_READ)
  def take(name):
   with (out/f'{tag}-{name}.bgra').open('xb') as g:g.write(frame)
  def guard(i,gen,seq,r,key):
   if r['frame']!=[i,gen,seq]:return False
   if mode=='C':
    return verify_bands(frame,r['bands'])==key
   return fullverify(frame,key) if mode=='B' else key==sha(frame)
  t0=now();cp=time.process_time_ns();r0=resource.getrusage(resource.RUSAGE_CHILDREN)
  p=subprocess.Popen(['/usr/bin/python3','-IB',str(here/('roi.py' if mode=='C' else 'instrumented.py')),str(root)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,env=dict(PATH='/usr/bin:/bin',LANG='C.UTF-8',XDG_RUNTIME_DIR=str(root)))
  try:
   hello=json.loads(p.stdout.readline())
   assert hello['pid']==p.pid
   h=sha(frame);cold=(now()-t0)/1e6
   assert h==base_oracle['home']
   ref['home']=h
   keys={};seq={};gens={};last={}
   def mark(n,step):
    d={'app':mem(p.pid),'verifier':mem('self')}
    sums={k:sum(v[k] for v in d.values())for k in d['app']}
    memory.append(dict(n=n,step=step,**d,**sums))
   def request(i,op,**extra):
    tx=now();b=json.dumps(dict(i=i,op=op,**extra),separators=(',',':')).encode()+b'\n'
    p.stdin.write(b);p.stdin.flush();sent=now()
    r=json.loads(p.stdout.readline());rx=now()
    spans=r.pop('spans')
    if not r.get('error'):r['spans']=spans
    return r,tx,sent,rx
   def call(i,op,**fields):
    start=now();auth={} if op=='open' else dict(key=keys[i],gen=gens[i])
    r,tx,sent,rx=request(i,op,**auth,**fields)
    if op=='open':
     keys[i]=r.pop('key');gens[i]=gens.get(i,0)+1;seq[i]=0
    if mode=='C':
     assert bool(r['bands'])==(op in ('entry','open','save','type'))
    seq[i]+=1;k=f'{i}:{gens[i]}:{seq[i]}:{op}'
    if calibrate:
     assert r['frame']==[i,gens[i],seq[i]] and sha(frame)==base_oracle[k]
     ref[k]=index(frame,tiles)
    else:assert guard(i,gens[i],seq[i],r,oracle[k]),(tag,k,r,sha(frame),oracle[k])
    pixels_ok=now()
    data_sha=None
    if op=='save':
     data=doc(i).read_bytes()
     assert data==(notes[i]+'\n').encode()
     data_sha=sha(data)
    verified=now()
    assert tx<=(r.get('event') or r['rendered'])<=r['rendered']<=rx<=verified
    row=dict(verified_sha=data_sha,pixels_ok=pixels_ok,name=k,op=op,i=i,gen=gens[i],seq=seq[i],t=start,sent=sent,rx=rx,verified=verified,**r)
    rows.append(row);last[i]=row
    return row
   def reject(label,i,op,reason,**extra):
    old=sha(frame)
    r,*_=request(i,op,**extra)
    assert r=={'error':reason} and sha(frame)==old
    negative.append(label)
   def doc(i):return root/f'doc-{i}-{gens[i]}.txt'
   def check(i,t):
    data=doc(i).read_bytes()
    assert data==(t+'\n').encode()
    last[i]['saved_sha']=sha(data)
   def close(i):
    r,*_=request(i,'close',key=keys[i],gen=gens[i])
    assert r['closed']==i and not doc(i).exists()
   def chain(i,actions):
    prev=None
    for op,kw in actions:
     cur=call(i,op,**kw)
     if prev:
      assert prev['verified']<=cur['sent'] and prev['verified']<=cur['event']
      prev.update(next_id=cur['name'],next_sent=cur['sent'],next_app=cur['event'])
     prev=cur
   notes={}
   mark(0,'app_ready')
   for i in range(1,N+1):
    notes[i]='Lá-%03d'%i
    chain(i,[('open',{}),('entry',{}),('type',dict(text=notes[i])),('save',{}),('entry',{})])
    assert rows[-2]['rev']==1;check(i,notes[i])
    mark(i,'active')
    if i in (1,44,100) and tag in ('C1',):
     with (out/f'{tag}-after-{i:03d}.roi').open('xb') as g:
      for a,b in bands:g.write(frame[a*4096:b*4096])
   reject('over capacity',101,'open','capacity')
   reject('wrong view',1,'save','unauthorized',key=keys[2],gen=1)
   reject('wrong generation',1,'save','unauthorized',key=keys[1],gen=2)
   reject('duplicate view',1,'open','busy')
   reject('document limit',1,'type','input',key=keys[1],gen=1,text='X'*65)
   if not calibrate:
    r=last[N];assert not guard(N,1,r['seq']-1,r,oracle[r['name']])
    assert not guard(N,1,r['seq'],r,oracle[last[1]['name']])
    negative+=['stale sequence','wrong pixels']
   # Three interleaved mouse holds, concurrent in wall time, processed serially.
   down=[call(i,'down') for i in (1,2,3)]
   assert all(r['held'] for r in down)
   for j in range(1,9):
    for i in (1,2,3):
     r=call(i,'move',x=67+j*(15+18*i));assert r['held'] and r['changes']==j
    if j==4:
     notes[4]+='-ok'
     chain(4,[('type',dict(text='-ok')),('save',{}),('entry',{})]);check(4,notes[4])
    if j==8:
     delay=down[-1]['event']+120000000-now()
     if delay>0:time.sleep(delay/1e9)
   ups=[]
   for i in (1,2,3):
    chain(i,[('up',dict(x=67+8*(15+18*i))),('entry',{})]);ups.append(rows[-2])
    assert not ups[-1]['held']
   overlap=(ups[0]['event']-down[-1]['event'])/1e6
   assert overlap>=120 and len(set(x['val'] for x in ups))==3
   mark(N,'post-hold')
   for i in (1,2,3):
    rr=call(i,'read');assert rr['val']==ups[i-1]['val']
   # Simulate N requests queued together at the broker; never race reuse of frame.
   load=[];enqueued=now()
   for i in range(1,N+1):
    r=call(i,'entry')
    load.append(dict(i=i,enqueued=enqueued,verified=r['verified'],name=r['name']))
   mark(N,'post-burst')
   for i in range(1,N+1):check(i,notes[i])
   old=keys[1];close(1)
   chain(1,[('open',{}),('entry',{})]);assert not doc(1).exists() and keys[1]!=old
   reject('old handle after reopen',1,'save','unauthorized',key=old,gen=1)
   for i in range(2,N+1):check(i,notes[i])
   for i in range(1,N+1):close(i)
   mark(0,'closed')
   assert not list(root.glob('doc-*'))
   p.stdin.write(b'quit\n');p.stdin.flush();assert p.wait(timeout=8)==0
   wall=(now()-t0)/1e6;cpu=(time.process_time_ns()-cp)/1e6
  finally:
   if p.poll() is None:p.stdin.close();p.wait(timeout=10)
   frame.close()
  r1=resource.getrusage(resource.RUSAGE_CHILDREN)
  report=dict(mode=mode,load_ms=load_ms,app_cpu_ms=1000*(r1.ru_utime+r1.ru_stime-r0.ru_utime-r0.ru_stime),tag=tag,count=N,app_pid=p.pid,qt=hello['version'],app_ready_ms=cold,wall_ms=wall,
              client_cpu_ms=cpu,holds_overlap_ms=overlap,negative=negative,rows=rows,memory=memory,burst=load,closed=True)
  (out/f'{tag}.json').write_text(json.dumps(report,separators=(',',':'))+'\n')
  if calibrate:
   assert set(ref)==set(base_oracle)
   # Store the reference dictionary without needing raw reference sheets per view.
   import zlib
   with (out/'tiles.z').open('wb') as fp:
    z=zlib.compressobj(3)
    for block in tiles:fp.write(z.compress(block))
    fp.write(z.flush())
   (out/'refs.json').write_text(json.dumps(ref))
   print('calibration blocks',len(tiles),'bytes',len(tiles)*CHUNK,flush=True)
  return report,ref

import zlib
load_ms=0
if len(sys.orig_argv)<2:raise RuntimeError()
if os.getenv('AETHER_TRIAL') is None:
 import shutil
 # Derive the ROI oracle offline from tiles whose full SHA matched the original.
 base=here/'run'
 ids=json.loads((base/'refs.json').read_text());ids.pop('home')
 tiledata=zlib.decompress((base/'tiles.z').read_bytes())
 result={}
 for name,indices in ids.items():
  raw=b''.join(tiledata[i*CHUNK:(i+1)*CHUNK] for i in indices)
  assert sha(raw)==base_oracle[name]
  reg=bands if name.split(':')[-1] in ('entry','open','save','type') else None
  result[name]=verify_bands(raw,reg)
 (out/'ref-roi.json').write_text(json.dumps(result,sort_keys=True))
 print('ROI cross-checked with all',len(result),'full-frame hashes',flush=True)
 del raw,tiledata,ids
 for tag in ('C1','C2','C3'):
  sub=dict(os.environ,AETHER_TRIAL=tag,AETHER_ROOT=str(out.resolve()))
  subprocess.run(['/usr/bin/python3','-IB',str(here/'roi_bench.py'),str(out/tag)],env=sub,check=True,timeout=35)
else:
 tag=os.environ['AETHER_TRIAL']
 base=Path(os.environ['AETHER_ROOT'])
 before=now()
 if tag[0]=='C':ora=json.loads((base/'ref-roi.json').read_text())
 elif tag[0]=='A':ora=base_oracle
 else:
  # Stream decompression; avoid concurrently materializing two complete dictionaries.
  ids=json.loads((base/'refs.json').read_text());ids.pop('home')
  count=max(max(v) for v in ids.values())+1
  assert count<10000
  z=zlib.decompressobj();buf=(base/'tiles.z').read_bytes();db=[]
  while not z.eof:
   part=z.decompress(buf,CHUNK);buf=z.unconsumed_tail
   if not part:break
   assert len(part)==CHUNK
   db.append(part)
  assert len(db)==count and z.eof and not z.unused_data
  ora={k:tuple(db[q] for q in v) for k,v in ids.items()}
  del ids,db,buf,z
  # Negative control checks all slices, not just text/ROI.
  item=ora['1:1:1:open'];fake=bytearray(b''.join(item)); assert fullverify(fake,item)
  for pos in (0,CHUNK-1,rawsize//2,rawsize-1):
   fake[pos]^=1;assert not fullverify(fake,item);fake[pos]^=1
  del fake
 load_ms=(now()-before)/1e6
 data,_=trial(tag,ora,tag[0])
 print(tag, data['app_ready_ms'],len(data['rows']),max(m['Rss'] for m in data['memory']),flush=True)
