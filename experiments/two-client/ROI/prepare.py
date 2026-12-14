"""Patch bundled Notes into a fixed, two-peer GUI server. Trusted local peers only."""
from pathlib import Path
import hashlib
s=Path('notes.orig.py').read_text()
assert hashlib.sha256(s.encode()).hexdigest()=='5587194f21bd41106d1e2939ed811d9e2650163db8db93bf44896d87a6f9b303'
s=s[:s.index('fd=os.open')] + '''import select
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
''' + s[s.index('MAX=100'):]
s=s.replace("'Workspace %03d'%i", "'Workspace %03d  /  generation %d'%(i,gen)")
s=s[:s.index('for raw in sys.stdin.buffer')]+'''# The pipe pair authenticates a fixed logical channel. Monotonic request
# ids prevent duplicate calls in a live session. Each channel has one
# acknowledged frame buffer. No queue of extra snapshots.
def invoke(i,op,text):
 v=views.get(i)
 d=dict(i=i,op=op,text=text)
 if v:d.update(gen=v.gen,key=v.key)
 return act(d)
if len(sys.argv)==5:
 # Calibrate using a fresh instance, including the actual rendered identity.
 for g in range(1,int(sys.argv[4])+1):
  for i in (1,2):
   pixels,frame=imgs[i]
   for op in ['open','entry','type','save','entry']:
    r=invoke(i,op,'lane-%d-%03d'%(i,g))
    assert r['frame'][:2]==[i,g]
    print(i,g,r['frame'][2],sha256(pixels).hexdigest())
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
  assert data.count(b'\\n')==1 and data.endswith(b'\\n')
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
  data=(' '.join(map(str,row))+'\\n').encode()
  assert os.write(w,data)==len(data)
assert not views
print(json.dumps({'writes':durable[1:],'closed':True}))
'''
Path('dual.py').write_text(s)

