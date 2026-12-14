"""Independent aggregation from traces; execute at repository root."""
from pathlib import Path
import json
from PIL import Image
from collections import Counter
assert not __import__('sys').flags.optimize
for root in (Path('.'), Path('ROI')):
 checks=Counter();latency=[];opening=[];holds=[];ms=1e6
 for d in [root/'test1',root/'test2']:
  trial=json.loads((d/'trial.json').read_text())
  for name in ('type-1-1.png','entry-1-1.png','entry-2-1.png'):
   assert Image.open(d/name).convert('RGBA').tobytes()==Image.open(Path('test1')/name).convert('RGBA').tobytes()
  x={}
  for i in (1,2):
   rows=[l.split() for l in (d/f'peer-{i}.trace').read_text().splitlines()]
   for r in rows:
    if r[3]=='OK' and r[2]!='close':
     x[i,int(r[0]),int(r[4])]=r
  for g in range(1,1+trial['holds']+trial['pairs']):
   for i in (1,2):
    opening.append((int(x[i,g,1][13])-int(x[i,g,1][6]))/ms)
    for j in (2,3,4):
     if g<=trial['holds'] and i==1 and j==3:continue
     latency.append((int(x[i,g,j+1][9])-int(x[i,g,j][6]))/ms)
   if g<=trial['holds']:
    before=int(x[1,g,3][12])
    holds.append((before-trial['clock'][g-1]['hold'])/ms)
    checks['B_save_verified']+=int(x[2,g,4][13])<=before
    checks['B_next_event']+=int(x[2,g,5][9])<=before
    checks['B_next_verified']+=int(x[2,g,5][13])<=before
 print(str(root),checks,len(holds),'holds, max',max(holds),'ms')
 for key,values in [('open_verified',opening),('action_to_next_event',latency)]:
  print(key, sum(v>10 for v in values),'late /',len(values),'max',max(values),'ms')

