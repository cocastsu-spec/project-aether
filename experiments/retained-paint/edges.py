"""Extra non-timed stress against fresh stock rendering, including same-view drag and Unicode."""
import hashlib,json,mmap,os,subprocess,tempfile,sys
from pathlib import Path
from collections import Counter
assert not sys.flags.optimize
here=Path(__file__).resolve().parent
def run(worker):
 with tempfile.TemporaryDirectory() as rootname:
  root=Path(rootname)
  with (root/'frame').open('w+b') as f:
   f.truncate(2621440)
   pixels=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)
  p=subprocess.Popen(['/usr/bin/python3','-IB',str(here/worker),rootname],stdin=subprocess.PIPE,stdout=subprocess.PIPE,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','XDG_RUNTIME_DIR':rootname,'AETHER_SHADOW':'1'})
  got=[];counts=Counter();keys={};seq={};saved={};gens={}
  sha=lambda b:hashlib.sha256(b).hexdigest()
  try:
   hello=json.loads(p.stdout.readline())
   assert hello['pid']==p.pid
   def req(i,op,**kw):
    if op!='open':kw.update(key=keys[i],gen=gens[i])
    p.stdin.write(json.dumps(dict(i=i,op=op,**kw)).encode()+b'\n');p.stdin.flush()
    r=json.loads(p.stdout.readline());s=r['spans']
    assert 'error' not in r, (i,op,r)
    if op=='open':
     keys[i]=r.pop('key');gens[i]=gens.get(i,0)+1;seq[i]=0;saved[i]=''
    path=root/f'doc-{i}-{gens[i]}.txt'
    if op=='close':
     assert r['closed']==i and not path.exists()
     return
    seq[i]+=1
    assert r['frame']==[i,gens[i],seq[i]]
    if worker=='retained.py':assert s['shadow_ok']
    counts[op+':'+s.get('mode','stock')]+=1
    digest=sha(pixels)
    if op=='type':saved[i]+=kw['text']
    data=None
    if op=='save':
     bs=path.read_bytes()
     assert bs==(saved[i]+'\n').encode()
     data=sha(bs)
    got.append([r['frame'],op,digest,data,r['held'] if op!='open' else None,r['val']])
   for i in (1,2):
    req(i,'open');req(i,'entry');req(i,'type',text='Đà Nẵng %d'%i);req(i,'type',text=' 測試 🙂');req(i,'save');req(i,'entry');req(i,'type',text='-thêm');req(i,'save')
    req(i,'down')
    for x in (67,77,200,956,955,956,550,67,777):req(i,'move',x=x)
    req(i,'up',x=777);req(i,'entry');req(i,'read')
   req(1,'entry');req(2,'save');req(1,'save')
   req(2,'close');req(2,'open');req(2,'entry');req(2,'type',text='abc'*21+'X');req(2,'save');req(2,'read')
   req(2,'close');req(1,'close')
   p.stdin.write(b'quit\n');p.stdin.flush();assert p.wait(timeout=10)==0
  finally:
   if p.poll() is None:p.stdin.close();p.wait(timeout=10)
   pixels.close()
  return got,dict(counts)
a,ca=run('instrumented.py');e,ce=run('retained.py')
assert a==e,len(a)
print(json.dumps({'stock':ca,'retained':ce,'matched':len(a),'rows':a},ensure_ascii=False,indent=2))

