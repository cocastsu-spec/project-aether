#!/usr/bin/env python3
"""Black-box local journal fence test. Intentionally no GUI, PID adoption or external requests."""
from __future__ import annotations

from dataclasses import asdict
import argparse
import hashlib
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import time


def check(value,message):
    if not value:raise AssertionError(message)


def module(root):
    sys.path.insert(0,str(root/'rc2-recovery'))
    import recovery
    check(Path(recovery.__file__).resolve()==root/'rc2-recovery'/'recovery.py','unexpected source')
    return recovery


def spawn(which,source,folder,ticket,op,mode):
    cfg={'src':str(source),'folder':str(folder),'ticket':asdict(ticket),'op':op,'mode':mode}
    proc=subprocess.run([sys.executable,'-I','-B',str(Path(__file__).resolve()),'--child',which],
                        input=json.dumps(cfg),capture_output=True,text=True,timeout=8)
    check(proc.returncode==(44 if which=='exit' else 0),f'child {which} failed: '+proc.stderr[:450])
    return json.loads(proc.stdout)


def child(which):
    cfg=json.load(sys.stdin)
    m=module(Path(cfg['src']))
    j=m.Journal(cfg['folder'])
    t=m.Ticket(**cfg['ticket'])
    op=cfg['op']
    if which=='exit':
        j.transition(t,'ARMED','STARTING')
        j.transition(t,'STARTING','READY',synthetic=True)
        if cfg['mode'] in ('dispatched','pending'):
            j.submit(t,op,'SAVE',ttl=30)
        if cfg['mode']=='dispatched':
            check(j.claim(t)==(op,'SAVE'),'missing dispatch')
        print(json.dumps({'pid':os.getpid(),'mode':cfg['mode']}),flush=True)
        os._exit(44)
    if which=='observe':
        observed=j.reconcile(t,timeout=.10)
        print(json.dumps({'pid':os.getpid(),'observed':observed['observed']}))
        return
    if which!='new-client':raise ValueError('unknown mode')
    def attempt(fn):
        try:
            response=fn()
            return {'refused':False,'result':response}
        except (m.Refused,m.Unconfirmed) as err:
            return {'refused':True,'class':type(err).__name__}
    fresh=m.nonce()
    other=m.nonce()
    saved=attempt(lambda:j.submit(t,fresh,'SAVE',ttl=1))
    close=attempt(lambda:j.submit(t,other,'CLOSE',ttl=1))
    duplicate=(attempt(lambda:j.call(t,'SAVE',op=op,timeout=.10)) if cfg['mode']!='idle' else None)
    replacement=attempt(lambda:j.transition(t,'ARMED','STARTING'))
    rotate=attempt(lambda:bool(j.create('new','rotated',previous=t)))
    history=j.history(t)
    new_mutations=[e for e in history if e['op_id'] in (fresh,other) and e['name'] in ('QUEUED','DISPATCHED')]
    # A supported claim after uncertainty must not dispatch outstanding writes.
    claim=attempt(lambda:j.claim(t))
    after=j.history(t)
    print(json.dumps(dict(pid=os.getpid(),fresh_save=saved,fresh_close=close,duplicate=duplicate,
         guardian_replace=replacement,rotate=rotate,new_mutations=new_mutations,claim=claim,history=after)))


def one(source,folder,mode):
    m=module(source)
    broker=m.Journal(folder)
    ticket=broker.create('review-owned','no-guest')
    op=m.nonce()
    exited=spawn('exit',source,folder,ticket,op,mode)
    observed=spawn('observe',source,folder,ticket,op,mode)
    reopened=spawn('new-client',source,folder,ticket,op,mode)
    dispatches=[e for e in reopened['history'] if e['name']=='DISPATCHED']
    allowed_count=1 if mode=='dispatched' else 0
    findings=[]
    if observed['observed']!='UNKNOWN':findings.append('unexpected initial observation')
    if len({exited['pid'],observed['pid'],reopened['pid']})!=3:findings.append('client identities not distinct')
    for label in ('fresh_save','fresh_close','guardian_replace','rotate'):
        if not reopened[label]['refused']:findings.append(label+' accepted')
    if reopened['duplicate'] is not None and not reopened['duplicate']['refused']:
        findings.append('unconfirmed effect claimed successful')
    if reopened['new_mutations']:findings.append('post-UNKNOWN writes queued or dispatched')
    if len(dispatches)!=allowed_count:findings.append('unexpected dispatch after uncertainty')
    if reopened['claim'].get('result') not in (None,[]):findings.append('work claim returned after uncertainty')
    return {'mode':mode,'status':'FAIL' if findings else 'PASS','findings':findings,
            'claimer':exited, 'observer':observed,'reopened':reopened}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path)
    p.add_argument('--out',type=Path)
    p.add_argument('--child',choices=['exit','observe','new-client'])
    args=p.parse_args()
    if args.child:return child(args.child)
    if not args.root or not args.out:p.error('provide --root PATH_TO_AETHER and --out FILE')
    source=args.root.resolve()
    code=source/'rc2-recovery'/'recovery.py'
    fingerprint=lambda:hashlib.sha256(code.read_bytes()).hexdigest()
    sha=fingerprint()
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent,prefix='journal-review-') as td:
        trials=[one(source,Path(td)/mode,mode) for mode in ('dispatched','pending','idle')]
    check(fingerprint()==sha,'source modified during review')
    status='PASS' if all(c['status']=='PASS' for c in trials) else 'FAIL'
    detail={'status':status,'scope':'Local synthetic journal only; no GUI or real guardian process lost.',
            'source_sha256':sha,'trials':trials}
    args.out.write_text(json.dumps(detail,indent=2)+'\n')
    print(status,sha,[(t['mode'],t['findings']) for t in trials])
    return 0 if status=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
