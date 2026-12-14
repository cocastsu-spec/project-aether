"""Verify original C traces and compute counts/timings; no rerunning app."""
from pathlib import Path
import sys,hashlib,statistics,math,json,collections
assert not sys.flags.optimize
from collections import namedtuple
from PIL import Image
here=Path(__file__).resolve().parent
R=namedtuple("R","g i op status seq writes t sent admit cb render rx read ok pixel")
from collections import defaultdict
stats=defaultdict(list)
neg=collections.Counter();ram=[];cold=[];held_complete=[];peer=[];lost=0;did=0;ok=0;cases=[]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def score(x):
 x=sorted(x)
 return dict(n=len(x),p50=round(statistics.median(x),4),p95=round(x[math.ceil(.95*len(x))-1],4),max=round(max(x),6),above10=sum(t>10 for t in x))
def one(root):
 global lost,did,ok
 d=json.loads((root/'trial.json').read_text())
 assert all(digest(here/k)==v for k,v in d['source'].items())
 assert len(set([*d['pids'].values(),d['driver']]))==4
 h,p=d['holds'],d['pairs'];n=h+p+1
 assert d['complete']=={'writes':[n,n],'closed':True}
 cold.append(d['cold_app_ready_ms']);mem=d['memory']
 ram.append(dict(app_only=mem[0],A_ready=mem[2],B_ready=mem[3],
  totals={field:{m['phase']:sum(o[field] for o in m['mem'].values()) for m in mem} for field in ('Rss','Pss','VmHWM')},
  max_individual={j:{field:max(m['mem'][j][field] for m in mem if j in m['mem']) for field in ('Rss','Pss','VmHWM')} for j in ('driver','app','1','2')}))
 o={}
 for line in (root/'oracle.txt').read_text().splitlines():
  i,g,s,k=line.split(); o[int(i),int(g),int(s)]=k
 assert len(o)==n*10 and all(o[1,g,s]!=o[2,g,s] for s in range(1,6) for g in range(1,n+1))
 groups=defaultdict(dict);failed=[]
 for i in (1,2):
  for l in (root/f'peer-{i}.trace').read_text().splitlines():
   a=l.split();r=R(*(x if j in (2,3,14) else int(x) for j,x in enumerate(a)))
   assert r.i==i and r.g in range(1,n+1)
   did+=1
   if r.status!='OK':
    neg[r.status]+=1
    assert not r.cb and not r.render
    if r.status=='DROPPED':lost+=1;assert r.g==n and r.op=='loss'
    if r.status in ('UNKNOWN','DUPLICATE'):assert r.writes==n and r.g==n
    if r.status in ('WRONG','BUSY','STALE'):assert r.writes==r.g-1
    continue
   ok+=1
   if r.op=='close': assert r.writes==r.g;continue
   assert r.pixel==o[i,r.g,r.seq]
   assert r.t<=r.admit<=r.render<=r.rx<=r.read<=r.ok
   assert r.t<=r.sent<=r.rx
   if r.seq!=1:assert r.admit<=r.cb<=r.render
   assert r.writes==r.g-int(r.seq<4)
   assert r.seq not in groups[r.g,i]
   groups[r.g,i][r.seq]=r
   if r.g<=h+p:
    prefix=('A_slow' if i==1 else 'B_during_A') if r.g<=h else 'paired'
    stats[prefix+'.request_to_admit'].append((r.admit-r.t)/1e6)
    stats[prefix+'.app_service'].append((r.render-r.admit)/1e6)
    stats[prefix+'.all_decoded'].append((r.ok-r.t)/1e6)
    if r.op=='open':stats[prefix+'.open_verified'].append((r.ok-r.t)/1e6)
 for g in range(1,n+1):
  for i in (1,2):
   x=groups[g,i]
   assert [r.op for r in x.values()]==(['open','entry','type','save','entry'] if g!=n else ['open','entry','type','entry'])
   if g==n:continue
   pre=('A_slow' if i==1 else 'B_during_A') if g<=h else 'paired'
   for j in (1,2,3,4):
    r=x[j];s=x[j+1]; assert r.ok<=s.t<=s.cb
    span=(s.cb-r.t)/1e6
    stats[pre+'.'+r.op+'_to_next_app'].append(span)
    stats[pre+'.'+r.op+'_to_next_sent'].append((s.sent-r.t)/1e6)
    if span>10 and not (i==1 and g<=h and j==3):
     failed.append((g,i,r.op,span))
  if g<=h:
   a,b=groups[g,1],groups[g,2];hold=d['clock'][g-1]['hold']
   assert a[3].rx<=hold<=b[1].t and a[3].read-hold>=50000000
   held_complete.append(b[5].ok<=a[3].read)
   stats['B_during_A.open_to_last_verified'].append((b[5].ok-b[1].t)/1e6)
   stats['A_hold_ms'].append((a[3].read-hold)/1e6)
  elif g<=h+p:
   a,b=groups[g,1],groups[g,2]
   stats['paired.wake_to_verified'].extend((x[1].ok-d['clock'][g-1]['paired'])/1e6 for x in (a,b))
   peer.append(max(a[1].t,b[1].t)<min(a[5].ok,b[5].ok))
 for i,s,label in ((1,3,'type'),(1,5,'entry'),(2,5,'entry')):
  file=root/f'{label}-{i}-1.png'
  im=Image.open(file);assert im.size==(1024,640)
  raw=im.convert('RGBA').tobytes('raw','BGRA')
  assert hashlib.sha256(raw[104*4096:168*4096]+raw[204*4096:274*4096]+raw[490*4096:554*4096]).hexdigest()==o[i,1,s]
 cases.append(dict(tag=root.name,misses_excluding_intended_stall=failed,holds=h,pairs=p))
for a in sys.argv[1:]:one(Path(a))
tot={}
for field in ('Rss','Pss','VmHWM'):
 t=[r['totals'][field] for r in ram]
 tot[field]=dict(peak=max(max(v.values()) for v in t),app_plus_driver=[v['app'] for v in t],extra_A_process=[v['client1']-v['pooled'] for v in t],extra_B_process=[v['client2']-v['client1'] for v in t],extra_both_live_vs_warm=max(max(v.values())-v['client2'] for v in t),extra_vs_app=max(max(v.values())-v['app'] for v in t))
assert neg==dict(BUSY=len(held_complete)+2*len(ram),WRONG=2*len(ram),STALE=2*len(ram),DROPPED=2*len(ram),UNKNOWN=2*len(ram),DUPLICATE=2*len(ram))
print(json.dumps(dict(cold_ms=cold,attempted_including_controls_closes_status=did,ok_including_closes=ok,other=neg,held_B_completed=[sum(held_complete),len(held_complete)],paired_overlap=[sum(peer),len(peer)],timings={k:score(v)for k,v in sorted(stats.items())},memory=tot,per_task_peaks=[m['max_individual']for m in ram],cases=cases),indent=2))

