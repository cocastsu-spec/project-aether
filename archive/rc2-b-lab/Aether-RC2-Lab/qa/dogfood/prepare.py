#!/usr/bin/env python3
from pathlib import Path
import argparse, hashlib, json, re, secrets

HERE=Path(__file__).resolve().parent
ROLES=('slider','editor','clicker')
FILES=('qa/qt_probe.py','qa/gui_gate.py','qa/video_gate.py','runtime/__init__.py','runtime/fleet.py',
       'runtime/offline.py','runtime/resources.py','runtime/surfaces.py','graphics/__init__.py','graphics/_qt_worker.py','graphics/_record.py')
def location(run):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,50}',run):raise ValueError('invalid campaign slug')
    return HERE/'runs'/run


def prepare(run, names):
    if len(set(names))!=3 or any(not re.fullmatch(r'[/a-zA-Z0-9_.-]{1,64}',n) for n in names):
        raise ValueError('expected three different participant names')
    root=location(run)
    root.mkdir(mode=0o700,exist_ok=False,parents=True)
    record={'run':run,'assignments':dict(zip(ROLES,names)),'source':{},'challenge':secrets.token_hex(3)}
    for rel in FILES:
        data=(HERE.parents[1]/rel).read_bytes()
        target=root/'pinned'/rel
        target.parent.mkdir(mode=0o700,exist_ok=True,parents=True)
        target.write_bytes(data)
        record['source'][rel]=hashlib.sha256(data).hexdigest()
    for rel,digest in record['source'].items():
        if hashlib.sha256((HERE.parents[1]/rel).read_bytes()).hexdigest()!=digest:
            raise ValueError('source drift; create a new campaign')
    (root/'campaign.json').write_text(json.dumps(record,indent=2)+'\n')
    print(run,record['assignments'])


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('run')
    ap.add_argument('names',nargs=3)
    arg=ap.parse_args()
    prepare(arg.run,arg.names)
