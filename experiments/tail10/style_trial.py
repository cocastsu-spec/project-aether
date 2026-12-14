"""A6 D6 D7 A7: both full frames. Only change in D: install existing QSS once at app scope."""
from pathlib import Path
import os,sys,subprocess
assert not sys.flags.optimize
app=Path('instrumented.py').read_text()
start=app.index('  self.win.setStyleSheet(');end=app.index('  def child',start)
sheet=app[start:end].strip().replace('self.win.setStyleSheet(','app.setStyleSheet(')
app=app[:start]+app[end:]
app=app.replace('root=Path(sys.argv[1])',sheet+'\nroot=Path(sys.argv[1])')
Path('style.py').write_text(app)
b=Path('bench.py').read_text().replace("str(here/'instrumented.py')","str(here/('style.py' if mode=='D' else 'instrumented.py'))").replace("if tag[0]=='A':","if tag[0] in ('A','D'):")
assert "if tag[0] in ('A','D'):" in b
Path('style_bench.py').write_text(b)
dst=Path('style_runs').resolve();dst.mkdir(mode=0o700)
for tag in ('A6','D6','D7','A7'):
 env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','AETHER_ROOT':str(dst),'AETHER_TRIAL':tag}
 with (dst/(tag+'.log')).open('xb') as log:
  rc=subprocess.run(['/usr/bin/python3','-IB','style_bench.py',str(dst/tag)],env=env,stdout=log,stderr=log,timeout=45)
  print(tag,rc.returncode,flush=True)
  if rc.returncode:
   print((dst/(tag+'.log')).read_text()[-800:])
   sys.exit(rc.returncode)
