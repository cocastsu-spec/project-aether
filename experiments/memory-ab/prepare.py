"""Extract only the pinned Visual20 source for a private control & candidate."""
from pathlib import Path
import hashlib,zipfile,sys,difflib
base=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
assert not sys.flags.optimize
arc=Path(sys.argv[1]).resolve()
assert sha(arc.read_bytes())=='e9ab4f369cc0a1f05fa83440748395d1160aa46963b754fef040087505f93429'
with zipfile.ZipFile(arc) as z:
    prefix='Aether-Visual20-Linux/opt/candidate/'
    pin=z.read(prefix+'SOURCE.sha256')
    assert sha(pin)=='48d3f6fb5334346ecd61ca5598e1323cf84a23eafad35718a582c8b6ac1457c7'
    for variant in ('A','B'):
        root=base/variant
        root.mkdir(mode=0o700)
        sums=[]
        for line in pin.decode().splitlines():
            h,f=line.split(maxsplit=1)
            p=root/f
            assert p.resolve().is_relative_to(root)
            data=z.read(prefix+str(Path(f)))
            assert sha(data)==h
            if variant=='B' and str(Path(f))=='runtime/offline.py':
                original=data.decode()
                key="        cmd = ['/usr/bin/unshare',"
                extra="""        # Dedicated Debian/glibc Qt workers: return large, short-lived
        # screenshot allocations to the OS rather than growing the heap.
        # No host-provided environment, isolation or capture changes.
        if payloads[0] == self.worker:
            inner.update(MALLOC_MMAP_THRESHOLD_='131072', MALLOC_TRIM_THRESHOLD_='131072',
                         MALLOC_ARENA_MAX='2')
"""
                assert original.count(key)==1
                patched=original.replace(key,extra+key)
                (base/'qt-memory.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),patched.splitlines(True),'a/'+f,'b/'+f)))
                data=patched.encode()
            p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            p.write_bytes(data)
            sums.append(sha(data)+'  '+f+'\n')
        (root/'SOURCE.sha256').write_text(''.join(sums))
        print(variant,sha((root/'SOURCE.sha256').read_bytes()))
