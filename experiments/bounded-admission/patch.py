from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile
import sys
p=Path(sys.argv[1])
assert sha256(p.read_bytes()).hexdigest()=='cce01006e4ce501c6d42b44807611e682d6265a1bd72a5b21a5c3755e878fcf5'
with ZipFile(p) as z:
 for name in ('dual.py','audit.py','convert.py','run.py','peer.c'):
  data=z.read(('ROI/' if name!='convert.py' else '')+name)
  assert Path(name).read_bytes()==data
def patch(name,items):
 p=Path(name);s=p.read_text()
 for a,b in items:
  assert s.count(a)==1,a
  s=s.replace(a,b)
 p.write_text(s)
patch('run.py',[
 ("now=time.monotonic_ns","gap=int(sys.argv[4]);assert gap in (0,2000000) and pairs%2==0\nnow=time.monotonic_ns"),
 ("put(A,0,at);put(B,0,at);clock.append(dict(g=g,paired=at))","""# A and B are requested at 'at'. Alternate the first eligibility slot.
     # Admission delay is NOT subtracted from common-request latencies.
     step=gap if g<=holds+pairs else 0
     ta,tb=(at,at+step) if (g-holds)%2 else (at+step,at)
     put(A,0,ta);put(B,0,tb);clock.append(dict(g=g,paired=at,release=[ta,tb]))"""),
 ("list(root.glob('*.trace'))","list(root.glob('*.saved'))+list(root.glob('*.trace'))"),
 ("clock=clock,memory=samples","clock=clock,gap_ns=gap,memory=samples,peer_bin=digest(here/'peer')"),
])
patch("peer.c",[
 ("static void filecheck(void){","""static char document[129][64];
static void filecheck(void){"""),
 ("assert(!memcmp(got,expect,n));assert(!fclose(f));","""assert(!memcmp(got,expect,n));assert(!ferror(f)&&feof(f));assert(!fclose(f));
 if(!document[g][0])memcpy(document[g],got,n);"""),
 ("assert(!fclose(logfptr)&&!munmap(map,SZ));","""snprintf(name,32,"peer-%d.saved",id);FILE *saved=fopen(name,"wx");assert(saved);
 for(int j=1;j<=rounds;j++)assert(fputs(document[j],saved)>=0);
 assert(!fclose(saved));
 assert(!fclose(logfptr)&&!munmap(map,SZ));"""),
])
