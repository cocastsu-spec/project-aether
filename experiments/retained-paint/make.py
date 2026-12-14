"""Build a private retained-render candidate against the exact Tail10 regression fixture."""
from pathlib import Path
from hashlib import sha256
import sys
assert not sys.flags.optimize
assert sha256(Path("bench.py").read_bytes()).hexdigest()=='3bafc543ef44478ad7a6927e42ca7303a0f48f289303668670c2d5db7ae27deb'
assert sha256(Path("instrumented.py").read_bytes()).hexdigest()=='0db8a027b0f8e6a48295c0949f524f2dee1898d08146c9a8bce2d559486dcfb0'
assert sha256(Path("original_hashes.json").read_bytes()).hexdigest()=='78792408d1499a26a2500dfc0422a48657f40a50968e81346944843f9d284cc4'
def rep(s,old,new):
 assert s.count(old)==1,old
 return s.replace(old,new)
a=Path('instrumented.py').read_text()
a=rep(a,'now=time.monotonic_ns', '''from PyQt5.QtGui import QRegion
from PyQt5.QtCore import QRect
now=time.monotonic_ns
# Private, static, hidden Notes only. No native windows, arbitrary third-party views or animations.
shadow=os.getenv("AETHER_SHADOW")=="1"
previous=None
master=None
op_for_render='home'
''')
a=rep(a,'''  self.win.render(frame)
  p=QPainter(frame)''','''  global previous,master
  key=(self.i,self.gen)
  mode='full'
  rects=0
  op=op_for_render
  if op=='open' and self.seq==0 and master is not None:
   # Home chrome is an actual single-render sample with identical blank controls.
   # Replace the ENTIRE canvas before painting the fresh title, never another peer's data.
   ctypes.memmove(int(frame.bits()),int(master.constBits()),1024*640*4)
   q=QRegion(self.title.geometry())
   self.win.render(frame,q.boundingRect().topLeft(),q)
   mode='template';rects=1
  elif op in ('entry','type','save','down','move','up') and previous is not None and previous[0]==key:
   q=QRegion()
   affected={'entry':(self.edit,),'type':(self.edit,self.state),'save':(self.state,self.save),
             'down':(self.bar,self.value),'move':(self.bar,self.value),'up':(self.bar,self.value)}[op]
   for control in affected:q=q.united(QRegion(control.geometry()))
   old=previous[1]
   if old!=(0,0):q=q.united(QRegion(QRect(old[0]-7,old[1]-7,15,15)))
   self.win.render(frame,q.boundingRect().topLeft(),q)
   mode='damage';rects=q.rectCount()
  else:
   # Switching an existing view, readback and unknown paths are never a cache hit.
   self.win.render(frame)
  spans['mode']=mode;spans['rects']=rects
  previous=(key,self.pointer)
  p=QPainter(frame)''')
a=rep(a,'''  p.end()
  spans['raster_cpu_end']''','''  p.end()
  if op=='home':master=frame.copy()
  if shadow:
   # Only in a separate correctness run: compare every pixel with a new independent full render.
   gold=QImage(1024,640,QImage.Format_ARGB32_Premultiplied)
   gold.fill(0)
   self.win.render(gold)
   g=QPainter(gold)
   if self.pointer!=(0,0):
    g.setPen(Qt.darkCyan);g.drawEllipse(QPoint(*self.pointer),5,5)
   g.end()
   if frame!=gold:
    from hashlib import sha256
    actual=pixels[:];expected=gold.constBits().asstring(1024*640*4)
    diff=[(j//4%1024,j//4096) for j,(x,y) in enumerate(zip(actual,expected)) if x!=y]
    raise ValueError(('shadow mismatch',key,self.seq+1,mode,op,len(diff),diff[:3],diff[-3:],sha256(actual).hexdigest(),sha256(expected).hexdigest()))
   spans['shadow_ok']=True
  spans['raster_cpu_end']''')
a=rep(a," receipt=act(json.loads(raw))"," data=json.loads(raw);op_for_render=data['op']\n receipt=act(data)")
a=rep(a," out({**receipt,'spans':spans})"," if receipt.get('error') or receipt.get('closed'):previous=None\n out({**receipt,'spans':spans})")
Path('retained.py').write_text(a)
b=Path('bench.py').read_text()
b=rep(b,"assert len(sys.argv)==2","assert len(sys.argv)==3")
b=rep(b,"str(here/'instrumented.py')","str(here/('instrumented.py' if mode=='A' else 'retained.py'))")
b=rep(b,"XDG_RUNTIME_DIR=str(root)","XDG_RUNTIME_DIR=str(root),AETHER_SHADOW='1' if mode=='S' else '0'")
b=rep(b,"else:assert guard(i,gens[i],seq[i],r,oracle[k]),(tag,k,r,sha(frame),oracle[k])","""else:
     actual=sha(frame)
     assert r['frame']==[i,gens[i],seq[i]] and actual==oracle[k],(tag,k,r,actual,oracle[k])""")
b=rep(b,"row=dict(verified_sha=data_sha,","row=dict(pixel_sha=actual,verified_sha=data_sha,")
b=rep(b,"if i in (1,44,100) and tag in ('A1','B1'):take('after-%03d'%i)","if tag=='S0' and i in (1,44,100):take('after-%03d'%i)")
# Use original save check, including before next callback, and timestamps.
b=b[:b.index("\nimport zlib\nload_ms=0")]+"""
load_ms=0
tag=sys.argv[2];assert tag[0] in 'AES'
result,_=trial(tag,base_oracle,tag[0])
print(tag,result['app_ready_ms'],len(result['rows']),max(m['Rss'] for m in result['memory']),flush=True)
"""
Path('run.py').write_text(b)

