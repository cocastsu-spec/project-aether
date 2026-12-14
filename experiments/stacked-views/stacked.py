#!/usr/bin/python3
"""Real pinned Qt Notes single-app memory/latency study. Linux Qt offscreen."""
import time
T0=time.monotonic_ns()
import sys,os,json,hashlib,tempfile,statistics,math,resource,collections,platform
from pathlib import Path
if sys.flags.optimize:raise RuntimeError("Do not use -O")
root=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
mode=sys.argv[1]
n=int(sys.argv[2]); k=int(sys.argv[3])
out=Path(sys.argv[4]).resolve()
assert mode in ['ref','measure'] and 1<=n<=100 and k==0 and (not k or n<=16)
out.mkdir(mode=0o700)
work=out/'notes'
work.mkdir(mode=0o700)
xdg=out/'run';xdg.mkdir(mode=0o700)
os.environ.update(QT_QPA_PLATFORM='offscreen',QT_SCALE_FACTOR='1',QT_AUTO_SCREEN_SCALE_FACTOR='0',XDG_RUNTIME_DIR=str(xdg),HOME=str(out))
src=(root/'_qt_worker.py').read_text()
assert sha(src.encode())==Path(root/'WORKER.sha256').read_text().split()[0]
assert src.count('def make_demo(width, height, box_id, task):')==1 and src.count('path=Path(os.environ["HOME"])/"work-note.txt"')==1
src=src.replace('def make_demo(width, height, box_id, task):','def make_demo(width, height, box_id, task, note_path):').replace('path=Path(os.environ["HOME"])/"work-note.txt"','path=note_path')
namespace={'__name__':'_qt_trial'}
exec(compile(src,'_qt_trial.py','exec'),namespace)
from PyQt5.QtWidgets import QApplication,QLineEdit,QPushButton,QLabel
from PyQt5.QtCore import Qt,QRect,QT_VERSION_STR
from PyQt5.QtTest import QTest
from PyQt5.QtGui import QImage
from collections import deque
now=time.monotonic_ns
app=QApplication(['aether-views']);app.setCursorFlashTime(0)
app.setQuitOnLastWindowClosed(False)
from PyQt5.QtWidgets import QStackedWidget
single=QStackedWidget();single.setFixedSize(1024,640)
single.show();single.activateWindow();app.processEvents()

meta={'qt':QT_VERSION_STR,'pid':os.getpid(),'python':sys.version,'platform':platform.platform(),'start_ns':T0,'mode':mode,'views_added':n,'history':k,'patched_worker_sha256':sha(src.encode()),'cgroup_readable':Path('/sys/fs/cgroup/memory.peak').is_file()}
assert app.platformName()=='offscreen'
def mem():
 a={}
 for l in (Path('/proc/self/smaps_rollup').read_text()+Path('/proc/self/status').read_text()).splitlines():
  name=l.split(':',1)[0]
  if name in ('Pss','Rss','VmHWM','Private_Dirty','Private_Clean','Anonymous'):a[name]=int(l.split()[1])*1024
 a['user_sys_ns']=time.process_time_ns()
 return a
def tag(i):return f'lab-{i:03d}'
def word(i):return f'V{i:03d}'
def patch(im,rect):
 sub=im.copy(QRect(*rect))
 assert sub.width()==rect[2] and sub.height()==rect[3]
 return sha(sub.constBits().asstring(sub.sizeInBytes()))
ID=(30,75,956,145)
TEXT=(38,274,706,84)
STATUS=(38,518,940,80)
def activate(v):
 w,e,b,*_=v
 single.setCurrentWidget(w)
 app.processEvents()
 assert app.activeWindow()==single and single.currentWidget()==w and w.isVisible()
def focus(q):
 q.setFocus(Qt.MouseFocusReason)
 QTest.mouseClick(q,Qt.LeftButton,Qt.NoModifier,q.rect().center())
 app.processEvents()
 assert q.hasFocus()
scratch=None
def frame(v):
 global scratch
 w,_,_,ring,_=v
 app.processEvents()
 if scratch is None:scratch=QImage(1024,640,QImage.Format_RGB32)
 w.render(scratch)
 im=scratch
 assert (im.width(),im.height(),im.depth(),im.sizeInBytes())==(1024,640,32,2621440)
 if k:ring.append(im)
 return im
def create(i):
 path=work/(tag(i)+'.txt')
 w=namespace['make_demo'](1024,640,tag(i),'Aether | Study '+tag(i),path)
 e=w.findChild(QLineEdit,'entry'); b=w.findChild(QPushButton,'button')
 obs=namespace['_Observer'](single)
 e.installEventFilter(obs);b.installEventFilter(obs)
 v=(w,e,b,deque(maxlen=k),obs)
 single.addWidget(w); activate(v); e.setFocus(Qt.OtherFocusReason); app.processEvents()
 return v
def oracle():
 refs={}
 for i in range(n+1):
  v=create(i);w,e,b,*_=v
  f=frame(v)
  t={'id':patch(f,ID),'empty':patch(f,TEXT),'untouched':patch(f,STATUS)}
  for j,txt in enumerate((word(i),word(i)+'R')):
   e.setFocus(Qt.MouseFocusReason)
   e.setText(txt);e.setCursorPosition(len(txt));e.deselect()
   f=frame(v)
   t[str(j)]=patch(f,TEXT)
   b.setFocus(Qt.MouseFocusReason)
   w.findChild(QLabel,'status').setText(f'Saved   ·   work-note.txt   ·   revision {j+1}')
   f=frame(v);t['saved'+str(j)]=patch(f,STATUS)
  refs[tag(i)]=t
  w.close();w.deleteLater();app.processEvents()
 assert len(set(x['id'] for x in refs.values()))==n+1
 assert len(set(x['0'] for x in refs.values()))==n+1
 (out/'ref.json').write_text(json.dumps(refs))
def stats(xs):
 a=sorted(xs)
 return {'n':len(a),'median':statistics.median(a),'p95':a[math.ceil(.95*len(a))-1],'max':max(a),'over10':sum(x>10 for x in a)}
def go():
 refs=json.loads(Path(sys.argv[5]).read_text())
 views=[]; rows=[]; events=[]; pre=mem()
 with (out/'trace.jsonl').open('x',buffering=1) as log:
  def cycle(i,j):
   v=views[i]; w,e,b,ring,obs=v
   target=word(i)+('R' if j else '')
   ref=refs[tag(i)]
   note=work/(tag(i)+'.txt')
   if j:assert note.read_bytes()==(word(i)+'\n').encode()
   else:assert not note.exists()
   first=now();activate(v)
   focus(e)
   t=now()
   QTest.keyClicks(e,'R' if j else target)
   typed=now()
   im=frame(v)
   assert patch(im,TEXT)==ref[str(j)],(i,j,'text',patch(im,TEXT),ref[str(j)])
   assert e.text()==target and w.property('note_dirty')
   check=now()
   focus(b)
   saved=now()
   response=frame(v)
   assert patch(response,STATUS)==ref['saved'+str(j)]
   assert patch(response,ID)==ref['id']
   was=note.read_bytes()
   assert was==(target+'\n').encode() and not w.property('note_dirty') and w.property('saved_revision')==j+1
   visible=now()
   focus(e)
   final=now()
   press=[a for a in obs.events if a['kind']=='press' and a['time_ns']>=t]
   assert [a['widget'] for a in press]==['button','entry']
   assert check<=press[0]['time_ns']<=saved<=visible<=press[1]['time_ns']<=final
   ev={'box':i,'pass':j,'key_to_pixels_ms':(check-t)/1e6,'key_to_next_press_ms':(press[0]['time_ns']-t)/1e6,'save_dispatch_ms':(saved-check)/1e6,'save_to_pixels_bytes_ms':(visible-check)/1e6,'save_to_next_press_ms':(press[1]['time_ns']-check)/1e6,'switch_focus_ms':(t-first)/1e6,'whole_ms':(final-first)/1e6,'note_sha':sha(was),'raw': [first,t,typed,check,press[0]['time_ns'],saved,visible,press[1]['time_ns'],final]}
   log.write(json.dumps(ev)+'\n');events.append(ev)
  for i in range(n+1):
   a=now();v=create(i)
   f=frame(v);r=refs[tag(i)]
   assert patch(f,ID)==r['id'] and patch(f,TEXT)==r['empty'] and patch(f,STATUS)==r['untouched']
   end=now()
   del f
   views.append(v)
   if not i:meta['interpreter_to_first_frame_ms']=(end-T0)/1e6
   cycle(i,0)
   assert all(views[j][1].text()==word(j) for j in range(i+1))
   rec={'box':i,'open_ms':(end-a)/1e6,'mem':mem(),'retained_image_payload':sum(x.sizeInBytes() for _,_,_,q,_ in views for x in q)}
   log.write(json.dumps(rec)+'\n');rows.append(rec)
  at_n=mem()
  for i in reversed(range(n+1)):cycle(i,1)
  for i,(w,e,b,ring,obs) in enumerate(views):
   assert e.text()==word(i)+'R'
   assert (work/(tag(i)+'.txt')).read_bytes()==(word(i)+'R\n').encode()
   assert w.property('saved_revision')==2
  after=mem()
  parity=[]
  for i in sorted({0,1,n,*range(10,n,10)}):
   v=views[i]
   activate(v)
   im=frame(v)
   stock=v[0].grab().toImage().convertToFormat(QImage.Format_RGB32)
   a=sha(im.constBits().asstring(im.sizeInBytes()))
   b=sha(stock.constBits().asstring(stock.sizeInBytes()))
   assert a==b
   parity.append(dict(box=i,full_rgb32_sha256=a,qt_grab_sha256=b))
  meta['parity_after_measurement']=parity
  for i in sorted({0,1,n}):
   activate(views[i])
   frame(views[i]).save(str(out/f'{i}.png'))
  for w,e,b,ring,obs in views:w.close()
  report={'meta':meta,'pre':pre,'after_one':rows[0]['mem'],'at_n':at_n,'after_revisit':after,'open':stats([r['open_ms'] for r in rows[1:]]),'baseline_open':rows[0]['open_ms'],'retained_image_payload':rows[-1]['retained_image_payload'],'ram':{},'loop':{}}
  for metric in ['Rss','Pss','VmHWM']:
   m=[r['mem'][metric] for r in rows]
   steps=[b-a for a,b in zip(m,m[1:])]
   report['ram'][metric]={'slope':(m[-1]-m[0])/n,'worst_jump':max(steps),'index_of_worst':steps.index(max(steps))+1,'peak':max(max(m),after[metric]),'jumps_over_10MB':sum(x>10_000_000 for x in steps),'delta_after_revisit':after[metric]-m[0]}
  for field in ['key_to_pixels_ms','key_to_next_press_ms','save_dispatch_ms','save_to_pixels_bytes_ms','save_to_next_press_ms','switch_focus_ms','whole_ms']:
   report['loop'][field]=stats([r[field] for r in events if r['box']!=0])
  print(json.dumps(report))
  (out/'report.json').write_text(json.dumps(report,indent=2))
if mode=='ref':oracle()
else:go()
