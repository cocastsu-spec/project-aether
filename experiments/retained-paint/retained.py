"""One local cooperative Qt app. Stdio endpoint for one trusted broker, NOT a security boundary."""
import sys,os,time,mmap,json,secrets,ctypes
from pathlib import Path
from PyQt5 import sip
from PyQt5.QtCore import Qt,QEvent,QPointF,QPoint,QT_VERSION_STR,QObject
from PyQt5.QtWidgets import QApplication,QWidget,QLabel,QPushButton,QLineEdit,QSlider,QStyleFactory
from PyQt5.QtGui import QImage,QMouseEvent,QInputMethodEvent,QFont,QPainter
from PyQt5.QtGui import QRegion
from PyQt5.QtCore import QRect
now=time.monotonic_ns
# Private, static, hidden Notes only. No native windows, arbitrary third-party views or animations.
shadow=os.getenv("AETHER_SHADOW")=="1"
previous=None
master=None
op_for_render='home'

app=QApplication(['notes','-platform','offscreen'])
app.setStyle(QStyleFactory.create('Fusion'))
app.setFont(QFont('DejaVu Sans',12))
root=Path(sys.argv[1])
fd=os.open(root/'frame',os.O_RDWR)
pixels=mmap.mmap(fd,1024*640*4)
os.close(fd)
frame=QImage(sip.voidptr(ctypes.addressof(ctypes.c_char.from_buffer(pixels))),1024,640,1024*4,QImage.Format_ARGB32_Premultiplied)
assert not frame.isNull()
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
  self.title=child(QLabel('Workspace %03d'%i if i else 'Shared app ready',self.win),(60,104,880,64),26)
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
 def progress(self,n):
  self.updates+=1;self.value.setText(str(n)+'%')
 def dirty(self):
  self.state.setText('Not saved')
 def write(self):
  spans['write_start']=now()
  spans['write_cpu_start']=time.process_time_ns()
  self.path.write_bytes((self.edit.text()+'\n').encode())
  spans['write_cpu_end']=time.process_time_ns()
  spans['write_end']=now()
  self.rev+=1;self.state.setText('Saved  /  '+str(self.rev))
 def render(self):
  spans['raster_start']=now()
  spans['raster_cpu_start']=time.process_time_ns()
  global previous,master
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
  p=QPainter(frame)
  # Per-view pointer marker (in-app, not a second system cursor).
  if self.pointer!=(0,0):
   p.setPen(Qt.darkCyan);p.drawEllipse(QPoint(*self.pointer),5,5)
  p.end()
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
  spans['raster_cpu_end']=time.process_time_ns()
  spans['raster_end']=now()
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
  self.win.deleteLater()
  QApplication.sendPostedEvents(None,QEvent.DeferredDelete)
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
spans={}
home=View(0,0)
out(dict(version=QT_VERSION_STR,pid=os.getpid(),**home.render()))
def act(d):
 i=d['i'];op=d['op']
 if not 1<=i<=MAX:return dict(error='capacity')
 if op=='open':
  if i in views:return dict(error='busy')
  gens[i]+=1
  v=views[i]=View(i,gens[i])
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
for raw in sys.stdin.buffer:
 if raw==b'quit\n':break
 spans={'accepted':now()}
 data=json.loads(raw);op_for_render=data['op']
 receipt=act(data)
 if receipt.get('error') or receipt.get('closed'):previous=None
 out({**receipt,'spans':spans})
assert not views
