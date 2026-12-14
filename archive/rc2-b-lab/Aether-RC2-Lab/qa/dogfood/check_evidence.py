"""Replay an extracted local evidence folder without modifying original evidence."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import shutil
import subprocess
import sys

base=Path(__file__).resolve().parent
for line in (base/'SHA256SUMS').read_text().splitlines():
    expected,rel=line.split('  ',1)
    f=(base/rel).resolve()
    if not f.is_relative_to(base) or hashlib.sha256(f.read_bytes()).hexdigest()!=expected:
        raise SystemExit('Evidence mismatch: '+rel)
with TemporaryDirectory() as tmp:
    dest=Path(tmp)
    for name in ('verify.py','prepare.py'):
        shutil.copyfile(base/name,dest/name)
    shutil.copytree(base/'runs',dest/'runs')
    source=dest/'runs'/'dogfood-01'/'verification.json'
    previous=json.loads(source.read_text())
    subprocess.run([sys.executable,'-B',str(dest/'verify.py'),'dogfood-01','--receipts',
                    *(previous['receipts'][role] for role in ('slider','editor','clicker'))],check=True)
    if previous!=json.loads(source.read_text()):
        raise SystemExit('Replay changed the result')
print('Evidence replay matched the captured result.')
