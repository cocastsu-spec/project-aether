"""Strictly serialized A/C/C/A, never skip misses. Requires the frozen pixel oracle."""
import os,sys,subprocess,shutil
from pathlib import Path
assert not sys.flags.optimize
here=Path(__file__).resolve().parent
target=Path(sys.argv[1]).resolve();target.mkdir(mode=0o700)
shutil.copy(here/'runsC/ref-roi.json',target/'ref-roi.json')
for tag in ('A4','C4','C5','A5'):
 env=dict(PATH='/usr/bin:/bin',LANG='C.UTF-8',AETHER_TRIAL=tag,AETHER_ROOT=str(target))
 subprocess.run(['/usr/bin/python3','-IB',str(here/'roi_bench.py' if tag[0]=='C' else here/'bench.py'),str(target/tag)],env=env,check=True,timeout=45)
