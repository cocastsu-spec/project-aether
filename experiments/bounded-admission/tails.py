"""Decompose every natural late action, in ns. Stages represent wall intervals, not CPU attribution."""
import sys,json,collections
from pathlib import Path
prefix=sys.argv[1];entries=json.loads(Path(sys.argv[2]).read_text())
out={}
for arm in 'AB':
 agg=collections.Counter();rows_out=[]
 for tag,g,i,op,ns in sorted(entries[arm]['late_rows_ns'],key=lambda r:r[-1],reverse=True):
  if op=='open':continue
  rows=[l.split() for l in (Path(prefix+tag)/f'peer-{i}.trace').read_text().splitlines() if int(l.split()[0])==g and l.split()[3]=='OK' and l.split()[2]!='close']
  r=next(r for r in rows if r[2]==op);s=rows[rows.index(r)+1]
  vals=[int(x) for x in (r[6],r[8],r[10],r[11],r[13],s[6],s[8],s[9])]
  costs={k:b-a for k,a,b in zip('wait service wake verify issue nextwait dispatch'.split(),vals,vals[1:])}
  assert vals[-1]-vals[0]==ns and min(costs.values())>=0
  agg[max(costs,key=costs.get)]+=1
  rows_out.append(dict(tag=tag,g=g,peer=i,op=op,ns=ns,stages=costs))
 assert len(rows_out)==entries[arm]['ms']['actions_to_qt']['over10']
 out[arm]=dict(longest_segment=agg,late_actions=rows_out)
print(json.dumps(out,indent=2))
