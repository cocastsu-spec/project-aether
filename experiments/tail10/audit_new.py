from pathlib import Path
import sys,json,hashlib,math,statistics,zlib
assert not sys.flags.optimize
load=lambda p:json.loads(Path(p).read_text())
sha=lambda b:hashlib.sha256(b).hexdigest()
meta=load('original_hashes.json'); ids=load('run/refs.json');ids.pop('home')
ref=load('runsC/ref-roi.json');tiles=zlib.decompress(Path('run/tiles.z').read_bytes())
assert len(ref)==len(ids)==641 and len(tiles)==30949376
bands=((100,171),(198,279),(484,560))
for key,ii in ids.items():
 frame=b''.join(tiles[i*16384:i*16384+16384] for i in ii)
 assert len(frame)==2621440 and sha(frame)==meta[key]
 if key.split(':')[-1] in ['entry','open','type','save']:
  frame=b''.join(frame[4096*a:4096*b]for a,b in bands)
 assert sha(frame)==ref[key]
for g in 'ABC':
 for i in [1,44,100]:
  key=f'{i}:1:5:entry'
  prefix='run' if g!='C' else 'runsC';suffix='roi' if g=='C' else 'bgra'
  assert sha(Path(f'{prefix}/{g}1/{g}1-after-{i:03}.{suffix}').read_bytes())==(ref if g=='C' else meta)[key]
def stats(v):
 a=sorted(v)
 return {'n':len(a),'p50':statistics.median(a),'p95':a[math.ceil(.95*len(a))-1],'max':a[-1],'over10':sum(x>10 for x in a)}
groups=[('A','run','A',range(1,4)),('B','run','B',range(1,4)),('C','runsC','C',range(1,4))]
if Path('matched').is_dir():
 groups.extend([('A_matched','matched','A',[4,5]),('C_matched','matched','C',[4,5])])
out={}
for label,folder,g,trials in groups:
 ds=[];rows=[]
 for j in trials:
  d=load(f'{folder}/{g}{j}/{g}{j}.json');ds.append(d)
  assert d['mode']==g and d['holds_overlap_ms']>=120 and d['closed'] and len(d['negative'])==8
  rr={r['name']:r for r in d['rows']}
  assert len(rr)==len(d['rows'])==641 and set(rr)==set(ids)
  for r in rr.values():
   s=r['spans']
   assert r['frame']==[r['i'],r['gen'],r['seq']]
   assert r['t']<=s['accepted']<=s['raster_start']<=s['raster_end']<=r['rendered']<=r['rx']<=r['pixels_ok']<=r['verified']
   if r['op']=='save':
    expected=('Lá-%03d'%r['i']+('-ok' if r['rev']==2 else '')+'\n').encode()
    assert r['verified_sha']==sha(expected) and s['accepted']<=r['event']<=s['write_start']<=s['write_end']<=s['raster_start']
   if 'next_id'in r:
    n=rr[r['next_id']]
    assert r['verified']<=n['t']<=r['next_app']==n['event'] and n['sent']==r['next_sent'] and n['i']==r['i'] and n['gen']==r['gen'] and n['seq']==r['seq']+1
    assert n['op']==dict(open='entry',entry='type',type='save',save='entry',up='entry')[r['op']]
   r['run']=d['tag'];rows.append(r)
  assert len(d['burst'])==100
 s={'startup_ms':[d['app_ready_ms'] for d in ds],'oracle_load_ms':[d['load_ms'] for d in ds],
 'burst':stats([(b['verified']-b['enqueued'])/1e6 for d in ds for b in d['burst']]),'rows':len(rows)}
 for k in ['Rss','Pss','VmHWM']:
  s[k]=dict(peak=max(m[k]for d in ds for m in d['memory']),ready=[d['memory'][0][k]for d in ds],at100=[d['memory'][100][k]for d in ds],step_max=max(v[k]-u[k]for d in ds for u,v in zip(d['memory'][:100],d['memory'][1:101])))
 for op in ['open','type','save','up']:
  rr=[r for r in rows if r['op']==op]
  s[op]={k:stats([(r[k]-r['t'])/1e6 for r in rr])for k in ['verified','next_sent','next_app']}
  r=max(rr,key=lambda z:z['next_app']-z['t']);z=r['spans']
  s[op]['slowest']={'run':r['run'],'id':r['name'],'admission':(z['accepted']-r['t'])/1e6,'before_render':(z['raster_start']-z['accepted'])/1e6,'write':(z.get('write_end',0)-z.get('write_start',0))/1e6,'write_cpu':(z.get('write_cpu_end',0)-z.get('write_cpu_start',0))/1e6,'raster':(z['raster_end']-z['raster_start'])/1e6,'raster_cpu':(z['raster_cpu_end']-z['raster_cpu_start'])/1e6,'response':(r['rx']-z['raster_end'])/1e6,'pixels':(r['pixels_ok']-r['rx'])/1e6,'bytes':(r['verified']-r['pixels_ok'])/1e6,'dependent':(r['next_app']-r['verified'])/1e6}
 out[label]=s
print(json.dumps(out,indent=2))
