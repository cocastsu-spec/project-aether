"""One local cooperative Qt app. Stdio endpoint for one trusted broker, NOT a security boundary."""
import sys,os,time,mmap,json,secrets,ctypes
from pathlib import Path
from PyQt5 import sip
from PyQt5.QtCore import Qt,QEvent,QPointF,QPoint,QT_VERSION_STR,QObject
from PyQt5.QtWidgets import QApplication,QWidget,QLabel,QPushButton,QLineEdit,QSlider,QStyleFactory
from PyQt5.QtGui import QImage,QMouseEvent,QInputMethodEvent,QFont,QPainter
now=time.monotonic_ns
app=QApplication(['notes','-platform','offscreen'])
app.setStyle(QStyleFactory.create('Fusion'))
app.setFont(QFont('DejaVu Sans',12))
root=Path(sys.argv[1])
import select
from hashlib import sha256
channels={}
imgs={}
for i in (1,2):
 read,write,fd=map(int,sys.argv[1+i].split(','))
 channels[read]=(i,write)
 pixels=mmap.mmap(fd,1024*640*4)
 os.close(fd)
 frame=QImage(sip.voidptr(ctypes.addressof(ctypes.c_char.from_buffer(pixels))),1024,640,1024*4,QImage.Format_ARGB32_Premultiplied)
 assert not frame.isNull()
 imgs[i]=(pixels,frame)
frame=imgs[1][1]
MAX=100
class View:
 def __init__(self,i,gen):
  self.i=i;self.gen=gen; self.key=secrets.token_hex(16);self.seq=0
  self.path=root/f'doc-{i}-{gen}.txt'
  self.focus=None;self.pointer=(0,0);self.drag=False;self.updates=0;self.rev=0
  self.win=QWidget();self.win.resize(1024,640)
  self.win.setStyleSheet("""QWidget {background:#ecf1f7;color:#142542;}
  QLineEdit {background:white; padding:12px; border:1px solid #9bafcb; border-radius:8px;}
  QPushButton {color:white; background:#166548; border-radius:8px; padding:4px;}
  QPushButton:pressed {background:#0d4836;}""")
  def child(obj,rect,font):
   obj.setGeometry(*rect);obj.setFont(QFont('DejaVu Sans',font))
   return obj
  child(QLabel('AETHER    /    NOTES',self.win),(60,44,840,36),12)
  self.title=child(QLabel('Workspace %03d  /  generation %d'%(i,gen) if i else 'Shared app ready',self.win),(60,104,880,64),26)
  self.edit=child(QLineEdit(self.win),(60,204,904,70),16);self.edit.setMaxLength(64)
  self.edit.setPlaceholderText('Type a note')
  self.bar=child(QSlider(Qt.Horizontal,self.win),(60,328,904,44),13);self.bar.setRange(0,100)
  self.value=child(QLabel('0%',self.win),(60,393,200,52),15)
  self.state=child(QLabel('New note',self.win),(60,490,580,64),15)
  self.save=child(QPushButton('Save',self.win),(741,490,223,64),15)
  self.bar.valueChanged.connect(self.progress)
  self.edit.textChanged.connect(self.dirty)
  self.save.clicked.connect(self.write)
  self.win.ensurePolished()
 def reset(self,g):
  # Reuse only pre-created widgets, not data or credentials.
  self.gen=g;self.key=secrets.token_hex(16);self.seq=0
  self.path=root/f'doc-{self.i}-{g}.txt'
  self.focus=None;self.pointer=(0,0);self.drag=False;self.rev=0
  self.title.setText('Workspace %03d  /  generation %d'%(self.i,g))
  self.edit.setText('');self.edit.setModified(False)
  self.bar.setValue(0);self.updates=0;self.value.setText('0%')
  self.state.setText('New note')
  assert not self.path.exists() and not self.edit.isUndoAvailable()
 def progress(self,n):
  self.updates+=1;self.value.setText(str(n)+'%')
 def dirty(self):
  self.state.setText('Not saved')
 def write(self):
  self.path.write_bytes((self.edit.text()+'\n').encode())
  self.rev+=1;self.state.setText('Saved  /  '+str(self.rev))
 def render(self):
  self.win.render(frame)
  p=QPainter(frame)
  # Per-view pointer marker (in-app, not a second system cursor).
  if self.pointer!=(0,0):
   p.setPen(Qt.darkCyan);p.drawEllipse(QPoint(*self.pointer),5,5)
  p.end()
  self.seq+=1
  return dict(frame=[self.i,self.gen,self.seq],rendered=now(),val=self.bar.value(),changes=self.updates,rev=self.rev)
 def mouse(self,point,typ,widget=None):
  self.pointer=point
  obj=widget if widget else self.win.childAt(QPoint(*point))
  local=obj.mapFrom(self.win,QPoint(*point))
  ev=QMouseEvent(typ,QPointF(local),Qt.NoButton if typ==QEvent.MouseMove else Qt.LeftButton,
      Qt.NoButton if typ==QEvent.MouseButtonRelease else Qt.LeftButton,Qt.NoModifier)
  app.sendEvent(obj,ev)
  return obj
 def click(self,point):
  obj=self.mouse(point,QEvent.MouseButtonPress)
  self.focus=obj
  self.mouse(point,QEvent.MouseButtonRelease,obj)
 def close(self):
  assert not self.drag and not self.bar.isSliderDown()
  self.path.unlink(missing_ok=True)
class Record(QObject):
 stamp=None
 def eventFilter(self,o,e):
  if e.type() in (QEvent.MouseButtonPress,QEvent.MouseButtonRelease,QEvent.MouseMove,QEvent.InputMethod):
   self.stamp=now()
  return False
rec=Record();app.installEventFilter(rec)
def out(d):
 print(json.dumps(d,separators=(',',':')),flush=True)
views={};gens=[0]*(MAX+1)
home=View(0,0)
out(dict(version=QT_VERSION_STR,pid=os.getpid(),**home.render()))
def act(d):
 i=d['i'];op=d['op']
 if not 1<=i<=MAX:return dict(error='capacity')
 if op=='open':
  if i in views:return dict(error='busy')
  gens[i]+=1
  v=views[i]=pool[i];v.reset(gens[i])
  return dict(key=v.key,**v.render())
 v=views.get(i)
 if not v or v.gen!=d.get('gen') or not secrets.compare_digest(v.key,d.get('key','')):
  return dict(error='unauthorized')
 rec.stamp=None
 if op=='close':
  v.close();del views[i]
  return dict(closed=i)
 if op=='entry':v.click((905,238))
 elif op=='type':
  t=d['text']
  if v.focus!=v.edit or not t.isprintable() or len((v.edit.text()+t).encode('utf-16-le'))>128:return dict(error='input')
  ev=QInputMethodEvent();ev.setCommitString(t);app.sendEvent(v.edit,ev)
 elif op=='save':v.click((846,516))
 elif op=='down' and not v.drag:
  v.mouse((67,350),QEvent.MouseButtonPress);v.drag=v.bar.isSliderDown()
  if not v.drag:return dict(error='no hold')
 elif op in ('move','up') and v.drag:
  x=d['x']
  if not 67<=x<=956:return dict(error='bounds')
  v.mouse((x,350),QEvent.MouseMove if op=='move' else QEvent.MouseButtonRelease,v.bar)
  if op=='up':
   v.drag=False;assert not v.bar.isSliderDown()
 elif op=='read':pass
 else:return dict(error='invalid')
 if op!='read':assert rec.stamp
 return dict(event=rec.stamp,held=v.drag,**v.render())
# The pipe pair authenticates a fixed logical channel. Monotonic request
# ids prevent duplicate calls in a live session. Each channel has one
# acknowledged frame buffer. No queue of extra snapshots.
def invoke(i,op,text):
 v=views.get(i)
 d=dict(i=i,op=op,text=text)
 if v:d.update(gen=v.gen,key=v.key)
 return act(d)
def roi(pixels):
 h=sha256()
 for y,n in ((104,64),(204,70),(490,64)):h.update(memoryview(pixels)[y*4096:(y+n)*4096])
 return h.hexdigest()
if len(sys.argv)!=5:
 assert sys.stdin.readline().strip()=='pool'
pool={}
for i in (1,2):
 frame=imgs[i][1]
 pool[i]=View(i,0)
 pool[i].render()
if len(sys.argv)!=5:print('pooled',flush=True)
if len(sys.argv)==5:
 # Calibrate using a fresh instance, including the actual rendered identity.
 for g in range(1,int(sys.argv[4])+1):
  for i in (1,2):
   pixels,frame=imgs[i]
   for op in ['open','entry','type','save','entry']:
    r=invoke(i,op,'lane-%d-%03d'%(i,g))
    assert r['frame'][:2]==[i,g]
    print(i,g,r['frame'][2],roi(pixels))
   invoke(i,'close','')
 sys.exit(0)
last=[0,0,0]
pending=[0,0,0]
done=[0,0,0]
durable=[0,0,0] # observed writes only; no fsync
while channels:
 for fd in select.select(list(channels),[],[],20)[0]:
  i,w=channels[fd]
  data=os.read(fd,512)
  admit=now()
  if not data:del channels[fd];continue
  assert data.count(b'\n')==1 and data.endswith(b'\n')
  target,g,ack,request,op,txt=data.decode('ascii').split()
  target,g,ack,request=map(int,(target,g,ack,request))
  r={};verdict='OK'
  if target!=i:verdict='WRONG'
  elif op=='lookup':
   verdict='UNKNOWN' if request==done[i] else 'ABSENT'
  elif request<=last[i]:verdict='DUPLICATE'
  elif op=='open' and (i in views or g!=gens[i]+1 or ack!=0):verdict='STALE'
  elif op!='open' and (g!=gens[i] or i not in views):verdict='STALE'
  elif ack!=pending[i]:verdict='BUSY'
  elif op not in ('open','entry','type','save','close','loss'):verdict='INVALID'
  else:
   frame=imgs[i][1]
   last[i]=request
   r=invoke(i,'save' if op=='loss' else op,txt)
   assert 'error' not in r
   pending[i]=r['frame'][2] if 'frame' in r else 0
   if op in ('save','loss'):
    durable[i]+=1
    done[i]=request
   if op=='loss':
    # Fault after actual file write + frame generation; suppress reply.
    continue
  row=(verdict,i,gens[i],pending[i],request,admit,r.get('event') or 0,r.get('rendered') or 0,durable[i])
  data=(' '.join(map(str,row))+'\n').encode()
  assert os.write(w,data)==len(data)
assert not views
print(json.dumps({'writes':durable[1:],'closed':True}))
