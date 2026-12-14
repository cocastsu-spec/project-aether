from pathlib import Path
p=Path('instrumented.py').read_text()
p=p.replace('MAX=100','''from PyQt5.QtCore import QRect
from PyQt5.QtGui import QRegion
MAX=100
# Full width always; title+text including typed caret, save regions & pointer.
bands=((100,171),(198,279),(484,560))
region=QRegion()
for y,b in bands:region=region.united(QRegion(QRect(0,y,1024,b-y)))
offset=region.boundingRect().topLeft()
limited=False''')
p=p.replace("  self.win.render(frame)", """  if limited:self.win.render(frame,offset,region)
  else:self.win.render(frame)""")
p=p.replace("  return dict(frame=", "  return dict(bands=bands if limited else None,frame=")
p=p.replace(" receipt=act(json.loads(raw))", """ request=json.loads(raw)
 limited=request['op'] in ('entry','open','save','type')
 receipt=act(request)""")
Path('roi.py').write_text(p)
b=Path('bench.py').read_text()
b=b.replace("def trial(tag,oracle,mode):", """bands=((100,171),(198,279),(484,560))
def verify_bands(frame,reg):
 if reg is None:return sha(frame)
 assert tuple(map(tuple,reg))==bands
 h=hashlib.sha256()
 for a,b in bands:h.update(memoryview(frame)[4096*a:4096*b])
 return h.hexdigest()
def trial(tag,oracle,mode):""")
b=b.replace("return fullverify(frame,key) if mode=='B' else key==sha(frame)", """if mode=='C':
    return verify_bands(frame,r['bands'])==key
   return fullverify(frame,key) if mode=='B' else key==sha(frame)""")
b=b.replace("str(here/'instrumented.py')", "str(here/('roi.py' if mode=='C' else 'instrumented.py'))")
b=b.replace("seq[i]+=1;k=", """if mode=='C':
     assert bool(r['bands'])==(op in ('entry','open','save','type'))
    seq[i]+=1;k=""")
b=b.replace("tag in ('A1','B1')", "tag in ('C1',)")
b=b.replace("    if i in (1,44,100) and tag in ('C1',):take('after-%03d'%i)", """    if i in (1,44,100) and tag in ('C1',):
     with (out/f'{tag}-after-{i:03d}.roi').open('xb') as g:
      for a,b in bands:g.write(frame[a*4096:b*4096])""")
b=b.replace(" trial('reference',None,'ref')", """ # Derive the ROI oracle offline from tiles whose full SHA matched the original.
 base=here/'run'
 ids=json.loads((base/'refs.json').read_text());ids.pop('home')
 tiledata=zlib.decompress((base/'tiles.z').read_bytes())
 result={}
 for name,indices in ids.items():
  raw=b''.join(tiledata[i*CHUNK:(i+1)*CHUNK] for i in indices)
  assert sha(raw)==base_oracle[name]
  reg=bands if name.split(':')[-1] in ('entry','open','save','type') else None
  result[name]=verify_bands(raw,reg)
 (out/'ref-roi.json').write_text(json.dumps(result,sort_keys=True))
 print('ROI cross-checked with all',len(result),'full-frame hashes',flush=True)
 del raw,tiledata,ids""")
b=b.replace("('A1','B1','B2','A2','A3','B3')", "('C1','C2','C3')")
b=b.replace("str(here/'bench.py')","str(here/'roi_bench.py')")
b=b.replace(" if tag[0]=='A':ora=base_oracle", """ if tag[0]=='C':ora=json.loads((base/'ref-roi.json').read_text())
 elif tag[0]=='A':ora=base_oracle""")
Path('roi_bench.py').write_text(b)
