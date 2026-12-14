"""Use one fresh app and verifier per trial (matched AEEA, serialized)."""
from pathlib import Path
import os,sys,subprocess
assert not sys.flags.optimize
out=Path(sys.argv[1]);out.mkdir(mode=0o700)
for tag in ('A1','E1','E2','A2'):
 env={'LANG':'C.UTF-8','PATH':'/usr/bin:/bin'}
 subprocess.run(['/usr/bin/python3','-IB','run.py',str(out/tag),tag],env=env,check=True,timeout=60)

