"""Independent joint deadlines from monotonic ns. Keeps BUSY, faults and natural misses separate."""
from collections import Counter,defaultdict,namedtuple
from pathlib import Path
from statistics import median
from math import ceil
import sys,json,hashlib
assert not sys.flags.optimize
prefix=sys.argv[1]
R=namedtuple('R','g i op status seq writes t sent admit cb render rx read ok pixel')
def score(ns):
 s=sorted(ns)
 return dict(n=len(s),over10=sum(v>10000000 for v in s),p50=median(s)/1e6,p95=s[ceil(.95*len(s))-1]/1e6,max=s[-1]/1e6)
def analyze(tags):
 stats=defaultdict(list);counts=Counter();assays=[];late=[]
 for tag in tags:
  root=Path(prefix+tag)
  d=json.loads((root/'trial.json').read_text())
  assert d['holds']==12 and d['pairs']==24 and d['complete']=={'writes':[37,37],'closed':True}
  gap=2000000 if tag[0]=='B' else 0
  assert d['gap_ns']==gap and len(d['clock'])==37
  table=defaultdict(dict)
  for i in (1,2):
   saved=(root/f'peer-{i}.saved').read_bytes()
   assert saved==b''.join(f'lane-{i}-{g:03d}\n'.encode('ascii') for g in range(1,38))
   counts['save_confirmed']+=36;counts['fault_write_bytes_not_receipt']+=1
   events=[]
   for l in (root/f'peer-{i}.trace').read_text().splitlines():
    r=R(*(w if j in (2,3,14) else int(w) for j,w in enumerate(l.split())))
    assert r.i==i and 1<=r.g<=37
    if r.status!='OK':
     events.append((r.g,r.op,r.status));assert not (r.cb or r.render or r.ok)
     counts[r.status]+=1
     continue
    if r.op=='close':
     counts['close']+=1;continue
    if r.g==37:
     counts['fault_round_other_frames']+=1;continue
    assert r.seq not in table[r.g,i]
    table[r.g,i][r.seq]=r
    counts['regular_verified_frame']+=1
   expected=[(2,'save','STALE'),(2,'save','WRONG'),(2,'entry','BUSY'),(37,'loss','DROPPED'),(37,'lookup','UNKNOWN'),(37,'save','DUPLICATE')]
   if i==1:expected.extend((g,'save','BUSY') for g in range(1,13))
   assert sorted(expected)==sorted(events)
  for g in range(1,37):
   a,b=table[g,1],table[g,2];clk=d['clock'][g-1]
   assert clk['g']==g
   if g<=12:
    counts['held_A']+=1
    assert a[3].rx<=clk['hold']<=b[1].t and a[3].read>=clk['hold']+50000000
    assert b[4].ok<=b[5].t<=b[5].cb<=b[5].ok
    stats['A_retention'].append(a[3].read-clk['hold'])
    for event,t in [('save_verified',b[4].ok),('next_qt',b[5].cb),('next_verified',b[5].ok)]:
     counts['held_B_'+event+'_by50ms']+=int(t<=clk['hold']+50000000)
     counts['held_B_'+event+'_by_A_read']+=int(t<=a[3].read)
     stats['B_since_hold_'+event].append(t-clk['hold'])
   else:
    assert clk['release']==[clk['paired']+gap*int((g-12)%2==k) for k in (0,1)]
    counts['paired']+=1
    counts['overlap']+=int(max(a[1].t,b[1].t)<min(a[5].ok,b[5].ok))
    counts['both_opens_by10']+=int(max(a[1].ok,b[1].ok)<=clk['paired']+10000000)
    counts['peer_1_admitted_first']+=int(a[1].admit<b[1].admit)
    if gap:
     counts['admitted_in_scheduled_order']+=int((a[1].admit<b[1].admit)==(g%2==1))
   for i,x in enumerate((a,b),1):
    assert set(x)==set(range(1,6))
    assert [x[k].op for k in range(1,6)]==['open','entry','type','save','entry']
    assert x[4].writes==x[5].writes==g
    for j in range(1,5):
     assert x[j].ok<=x[j+1].t<=x[j+1].admit<=x[j+1].cb<=x[j+1].render
    if g<=12:
     if i==2:
      stats['B_held_save_to_qt'].append(x[5].cb-x[4].t)
     continue
    release=clk['release'][i-1]
    assert x[1].t>=release>=clk['paired']
    start=clk['paired']
    times=dict(open_from_common=x[1].ok-start,open_from_peer=x[1].ok-x[1].t,release_to_peer=x[1].t-release,
               common_to_admit=x[1].admit-start,common_to_first_qt=x[2].cb-start,
               common_to_last_verified=x[5].ok-start,verified_save_to_qt=x[5].cb-x[4].ok)
    for k,val in times.items():stats[k].append(val)
    if gap:stats['deferred_open' if release>start else 'leading_open'].append(times['open_from_common'])
    for j in range(1,6):
     r=x[j]
     stats['peer_to_admit'].append(r.admit-r.t)
     stats['app_service'].append(r.render-r.admit)
     if j==1 and times['open_from_common']>10000000:
      late.append([tag,g,i,'open',times['open_from_common']])
     if 2<=j<=4:
      dt=x[j+1].cb-r.t
      stats['actions_to_qt'].append(dt);stats[r.op+'_to_qt'].append(dt)
      stats[f'actions_peer_{i}'].append(dt)
      if dt>10000000:
       late.append([tag,g,i,r.op,dt])
  sample=d['memory']
  def total(s,field):return sum(pid[field]for pid in s['mem'].values())
  mem={}
  for field in ('Rss','Pss'):
   initial=total(sample[0],field);peak=max(total(s,field) for s in sample)
   mem[field]=dict(initial=initial,peak=peak,delta=peak-initial)
  assays.append(dict(tag=tag,memory=mem,cold_app_ms=d['cold_app_ready_ms']))
 return dict(outcomes=dict(counts),ms={k:score(v) for k,v in stats.items()},runs=assays,late_rows_ns=late)
names=['A1','B1','B2','A2']
for file in ('oracle.txt','type-1-1.png','entry-1-1.png','entry-2-1.png'):
 assert len({hashlib.sha256((Path(prefix+tag)/file).read_bytes()).digest()for tag in names})==1
assert len({json.loads((Path(prefix+tag)/'trial.json').read_text())['peer_bin']for tag in names})==1
print(json.dumps({arm:analyze([arm+'1',arm+'2']) for arm in 'AB'} |
 {'per_run':{tag:{k:v for k,v in analyze([tag])['ms'].items() if k in ('open_from_common','actions_to_qt','save_to_qt','app_service')}for tag in names}},indent=2))
