"""Recompute statistics and validate samples without running the Qt app."""
from pathlib import Path
import json,math,statistics,sys,hashlib
from PIL import Image
assert not sys.flags.optimize
d=Path(sys.argv[1]);sha=lambda x:hashlib.sha256(x).hexdigest()
oracle=json.loads((d/'oracle.json').read_text())
out={};rows=[];burst=[];samples=0
assert len(oracle)==642
for name in ['run1','run2','run3']:
 t=json.loads((d/f'{name}.json').read_text());assert t['count']==100 and t['closed']
 assert t['holds_overlap_ms']>=120 and len(set(t['negative']))==8
 assert len(t['rows'])==641
 by_id={r['name']:r for r in t['rows']};assert set(by_id)==set(oracle)-{'home'}
 for row in by_id.values():
  assert row['t']<=(row.get('event') or row['rendered'])<=row['rendered']<=row['rx']<=row['verified']
  assert row['frame']==[row['i'],row['gen'],row['seq']]
  if 'next_id' in row:
   nxt=by_id[row['next_id']]
   assert nxt['i']==row['i'] and nxt['seq']==row['seq']+1
   assert row['verified']<=nxt['t'] and row['next_sent']==nxt['sent'] and row['next_app']==nxt['event']
  if 'saved_sha' in row:
   text='Lá-%03d'%row['i']
   if row['i']==4 and row['seq']>5:text+='-ok'
   assert row['saved_sha']==sha((text+'\n').encode())
 for i in range(1,101):assert 'saved_sha' in by_id[f'{i}:1:5:entry']
 for part,positions in [('after',[1,2,3,100]),('drag',[1,2,3])]:
  for i in positions:
   key=f'{i}:1:5:entry' if part=='after' else f'{i}:1:17:read'
   base=d/f'{name}-{part}-{i:03d}'
   if base.with_suffix('.bgra').exists():
    image=Image.frombytes('RGBA',(1024,640),base.with_suffix('.bgra').read_bytes(),'raw','BGRA')
    image.save(base.with_suffix('.png'))
   image=Image.open(base.with_suffix('.png'));assert image.size==(1024,640)
   assert sha(image.tobytes('raw','BGRA'))==oracle[key]
   samples+=1
 marks=t['memory'];assert [m['n'] for m in marks[:101]]==list(range(101))
 n={}
 for f in ['Rss','Pss','VmHWM','private']:
  n[f]=dict(initial=marks[0][f],at1=marks[1][f],at3=marks[3][f],at100=marks[100][f],peak=max(x[f]for x in marks),max_delta=max(b[f]-a[f]for b,a in zip(marks[:100],marks[1:101])))
 for z in t['burst']:
  assert z['verified']==by_id[z['name']]['verified']
 rows.extend(t['rows']);burst.extend(t['burst'])
 out[name]=dict(memory=n,**{k:t[k]for k in ['app_ready_ms','app_cpu_ms','client_cpu_ms','wall_ms','holds_overlap_ms']})
def stats(a):
 a=sorted(a)
 return {'n':len(a),'p50':statistics.median(a),'p95':a[math.ceil(.95*len(a))-1],'max':a[-1],'misses':sum(x>10 for x in a)}
out['sample_png_matches']=samples
out['interactive']={}
for op in ('open','entry','type','save','up'):
 xs=[r for r in rows if r['op']==op and 'next_id' in r]
 out['interactive'][op]={f:stats((r[f]-r['t'])/1e6 for r in xs) for f in ('verified','next_sent','next_app')}
out['all_frame_finish']=stats((r['verified']-r['t'])/1e6 for r in rows)
out['burst']=stats((z['verified']-z['enqueued'])/1e6 for z in burst)
print(json.dumps(out,indent=2))
