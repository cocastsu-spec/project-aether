import hashlib, json,math,statistics
from pathlib import Path
from PIL import Image
root=Path('results')
sha=lambda raw:hashlib.sha256(raw).hexdigest()
assert not __debug__ is False
oracle=json.loads((root/'ref/ref.json').read_text())
def summary(a):
 return dict(n=len(a),p50=statistics.median(a),p95=sorted(a)[math.ceil(.95*len(a))-1],max=max(a),over10=sum(x>10 for x in a))
allg={}
for group in 'ABCDEF':
 pts=[]; samples=[]; seq=[]; finals=0
 for rd in range(1,3+(group in 'DEF')):
  d=root/(group+str(rd))
  report=json.loads((d/'report.json').read_text())
  additions=report['meta']['views_added']
  read=[json.loads(l) for l in (d/'trace.jsonl').read_text().splitlines()]
  opens=[x for x in read if 'open_ms' in x]
  actions=[x for x in read if 'raw' in x]
  assert [r['box'] for r in opens]==list(range(1+additions))
  assert [r['box'] for r in actions]==list(range(1+additions))+list(reversed(range(1+additions)))
  for r in actions:
   i=r['box'];assert r['raw']==sorted(r['raw']);a,b,c,check,click,e,f,nextq,z=r['raw']
   assert r['key_to_next_press_ms']==(click-b)/1e6 and r['save_to_next_press_ms']==(nextq-check)/1e6
   assert r['whole_ms']==(z-a)/1e6
   payload=(f'V{i:03d}'+('R' if r['pass'] else '')+'\n').encode()
   assert sha(payload)==r['note_sha']
   if r['pass']==1:
    assert payload==(d/'notes'/f'lab-{i:03d}.txt').read_bytes();finals+=1
  for field in ['Rss','Pss','VmHWM']:
   values=[op['mem'][field] for op in opens]
   assert max(b-a for a,b in zip(values,values[1:]))==report['ram'][field]['worst_jump']
   assert report['ram'][field]['slope']==(values[-1]-values[0])/additions
  if group in 'EF':assert len(report['meta']['parity_after_measurement'])==12 and all(a['full_rgb32_sha256']==a['qt_grab_sha256'] for a in report['meta']['parity_after_measurement'])
  for p in sorted(d.glob('*.png')):
   im=Image.open(p).convert('RGBA')
   assert im.size==(1024,640)
   for box,key in [((30,75,986,220),'id'),((38,518,978,598),'saved1')]:
    assert sha(im.crop(box).tobytes('raw','BGRA'))==oracle['lab-'+p.stem.zfill(3)][key]
  pts.extend(op['open_ms'] for op in opens[1:])
  samples.extend(x for x in actions if x['box'])
  seq.append(report)
 item={'open_ms':summary(pts),'warm_views_saved_twice':len(pts),'final_notes_including_base':finals}
 for field in ['Rss','Pss','VmHWM']:
  item[field]={k:max(r['ram'][field][k] for r in seq) for k in ['peak','slope','worst_jump','delta_after_revisit']}
 for k in ['switch_focus_ms','key_to_next_press_ms','save_to_next_press_ms','save_dispatch_ms','whole_ms']:
  item[k]=summary([r[k] for r in samples])
 allg[group]=item
print(json.dumps(allg,indent=2))
