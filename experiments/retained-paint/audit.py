"""Offline verifier for E. Usage: /usr/bin/python3 -IB audit.py [directory]."""
import sys,json,hashlib,collections,math,statistics
from pathlib import Path
assert not sys.flags.optimize
folder=Path(sys.argv[1] if len(sys.argv)>1 else '.')
load=lambda f:json.loads((folder/f).read_text())
sha=lambda b:hashlib.sha256(b).hexdigest()
gold=json.loads(Path(__file__).with_name('original_hashes.json').read_text());gold.pop('home')
assert len(gold)==641
def stat(nums):
 v=sorted(nums)
 return dict(n=len(v),p50=statistics.median(v),p95=v[math.ceil(.95*len(v))-1],max=v[-1],over10=sum(x>10 for x in v))
def parts(r):
 s=r['spans']
 return dict(tag=r['tag'],name=r['name'],total=(r['next_app']-r['t'])/1e6,request=(s['accepted']-r['t'])/1e6,
  prepaint=(s['raster_start']-s['accepted'])/1e6,write_in_prepaint=(s.get('write_end',0)-s.get('write_start',0))/1e6,
  write_cpu=(s.get('write_cpu_end',0)-s.get('write_cpu_start',0))/1e6,
  paint=(s['raster_end']-s['raster_start'])/1e6,paint_cpu=(s['raster_cpu_end']-s['raster_cpu_start'])/1e6,
  receipt=(r['rx']-s['raster_end'])/1e6,checks=(r['pixels_ok']-r['rx'])/1e6,read_bytes=(r['verified']-r['pixels_ok'])/1e6,after_checks=(r['next_app']-r['verified'])/1e6)
def validate(tag):
 d=load('proof/S0.json' if tag=='S0' else f'timed/{tag}/{tag}.json')
 assert d['tag']==tag and d['mode']==tag[0] and len(set(d['negative']))==8 and d['holds_overlap_ms']>=120 and d['closed']
 rows=d['rows'];assert len(rows)==len(gold)==641 and {r['name'] for r in rows}==set(gold)
 assert len(d['burst'])==100
 assert len(d['memory'])==104 and [m['n'] for m in d['memory'][:101]]==list(range(101))
 for m in d['memory']:
  for key in ('Pss','Rss','VmHWM'):
   assert m[key]==m['app'][key]+m['verifier'][key]
 for ix,r in enumerate(rows):
  assert r['frame']==[r['i'],r['gen'],r['seq']]
  assert r['name']==f"{r['i']}:{r['gen']}:{r['seq']}:{r['op']}" and r['pixel_sha']==gold[r['name']]
  s=r['spans'];assert bool(s.get('shadow_ok'))==(tag=='S0')
  assert r['t']<=s['accepted']<=s['raster_start']<=s['raster_end']<=r['rendered']<=r['rx']<=r['pixels_ok']<=r['verified']
  if r['op']=='save':
   expect=('Lá-%03d'%r['i']+('-ok' if r['rev']==2 else '')+'\n').encode()
   assert r['verified_sha']==sha(expect) and s['accepted']<=r['event']<=s['write_start']<=s['write_end']<=s['raster_start']
  if 'next_id'in r:
   n=rows[ix+1]
   assert n['name']==r['next_id'] and n['seq']==r['seq']+1 and n['i']==r['i'] and n['gen']==r['gen']
   assert r['verified']<=n['t']<=r['next_app']==n['event'] and n['sent']==r['next_sent']
   assert n['op']==dict(open='entry',entry='type',type='save',save='entry',up='entry')[r['op']]
  r['tag']=tag
 assert sum(r['op']=='save' for r in rows)==101
 if tag[0]!='A':assert collections.Counter(r['spans']['mode']for r in rows)==dict(template=101,damage=406,full=134)
 return d
shadow=validate('S0')
for i in (1,44,100):
 assert sha((folder/f'proof/S0-after-{i:03d}.bgra').read_bytes())==gold[f'{i}:1:5:entry']
edge=load('edges.json');assert edge['matched']==len(edge['rows'])==50 and edge['retained']['move:damage']==18
out={'fresh_shadow':641,'extra_cases':edge['matched']}
for arm in 'AE':
 ds=[validate(arm+str(j)) for j in (1,2)]
 rows=[r for d in ds for r in d['rows']]
 s=dict(frames=len(rows),saves=sum(r['op']=='save' for r in rows),denials=sum(len(d['negative']) for d in ds),cold_ms=[d['app_ready_ms'] for d in ds],trial_ms=[d['wall_ms']for d in ds],app_cpu_ms=[d['app_cpu_ms']for d in ds],verifier_cpu_ms=[d['client_cpu_ms']for d in ds],held_ms=[d['holds_overlap_ms']for d in ds],burst=stat([(b['verified']-b['enqueued'])/1e6 for d in ds for b in d['burst']]))
 for k in ('Rss','Pss','VmHWM'):
  s[k]=dict(ready=[d['memory'][0][k] for d in ds],at1=[d['memory'][1][k]for d in ds],at100=[d['memory'][100][k]for d in ds],
            peak=max(m[k]for d in ds for m in d['memory']),max_step=max(v[k]-u[k]for d in ds for u,v in zip(d['memory'][:100],d['memory'][1:101])))
 for op in ('open','entry','type','save','up','move','down','read'):
  rr=[r for r in rows if r['op']==op]
  item={'verified':stat([(r['verified']-r['t'])/1e6 for r in rr]),
        'raster':stat([(r['spans']['raster_end']-r['spans']['raster_start'])/1e6 for r in rr])}
  pairs=[r for r in rr if 'next_id' in r]
  if pairs:
   for k in ('next_sent','next_app'):item[k]=stat([(r[k]-r['t'])/1e6 for r in pairs])
   item['slowest']=parts(max(pairs,key=lambda r:r['next_app']-r['t']))
   item['per_trial']={d['tag']:stat([(r['next_app']-r['t'])/1e6 for r in pairs if r['tag']==d['tag']])for d in ds}
  s[op]=item
 s['all_actions']=stat([(r['verified']-r['t'])/1e6 for r in rows])
 s['all_chains']=stat([(r['next_app']-r['t'])/1e6 for r in rows if 'next_id' in r])
 out[arm]=s
print(json.dumps(out,indent=2))
