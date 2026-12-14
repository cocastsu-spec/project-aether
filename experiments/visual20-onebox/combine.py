from pathlib import Path
import shutil,subprocess,hashlib
from hashlib import sha256
root=Path('merged')
s=Path('tuned');assert sha256((s/'SOURCE.sha256').read_bytes()).hexdigest()=='935c6d1f38417cc75911eef862b47027391bc41b75d1552ad0b83980fae37899'
shutil.copytree(s,root)
f=root/'runtime/offline.py';prev=sha256(f.read_bytes()).hexdigest()
subprocess.run(['patch','--batch','-p1','-d','merged'],input=Path('qt-memory.patch').read_bytes(),check=True)
p=root/'SOURCE.sha256'
p.write_text(p.read_text().replace(prev,sha256(f.read_bytes()).hexdigest()))
print(sha256(p.read_bytes()).hexdigest())
t=Path('run.py').read_text().replace("here/'tuned' if sys.argv[1]=='tuned'", "here/'merged' if sys.argv[1]=='tuned'")
Path('mergedrun.py').write_text(t)
