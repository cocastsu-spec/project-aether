"""Reproducible Aether controller-restart exercise, synthetic data only."""
from __future__ import annotations

from dataclasses import asdict
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from recovery import Journal, Ticket, run_guardian, nonce, Refused, Unconfirmed


def child(mode):
    # Trusted test controller capability via anonymous pipe, never argv or shared logs.
    cfg=json.load(sys.stdin)
    j=Journal(cfg['directory'])
    t=Ticket(**cfg['ticket'])
    if mode=='guardian':
        run_guardian(j,t,lifetime=20)
        return
    if mode=='client1':
        before=j.call(t,'PROBE')
        print(json.dumps(dict(pid=os.getpid(),receipt=before)),flush=True)
        j.submit(t,cfg['op'],'SAVE')
        os._exit(42)  # committed intent; controller never reads the save response
    if mode=='client2':
        reconciliation=j.reconcile(t)
        require(reconciliation['observed']=='LIVE','No live host proof')
        after=reconciliation['receipt']
        prior=j.call(t,'SAVE',cfg['op'])
        fresh=j.call(t,'PROBE')
        close=j.call(t,'CLOSE')
        print(json.dumps(dict(pid=os.getpid(),after=after,duplicate=prior,fresh=fresh,close=close)))
        return
    if mode=='crash-synthetic':
        j.transition(t,'ARMED','STARTING')
        j.transition(t,'STARTING','READY',diagnostic_pid=cfg['pretend_pid'])
        j.submit(t,cfg['op'],'SAVE')
        if not j.claim(t):
            raise RuntimeError("No dispatch intent")
        os._exit(43)  # simulate losing a guardian after dispatch, no app spawned
    raise ValueError(mode)


def launch(mode, j, t, **kw):
    p=sp.Popen([sys.executable,'-I','-B',str(Path(__file__).resolve()),mode],stdin=sp.PIPE,
               stdout=sp.PIPE,stderr=sp.PIPE, text=True, close_fds=True)
    p.stdin.write(json.dumps(dict(directory=str(j.root),ticket=asdict(t),**kw)))
    p.stdin.close()
    p.stdin=None
    return p


def result(p,code=0,timeout=15):
    out,err=p.communicate(timeout=timeout)
    if p.returncode != code:
        raise RuntimeError(f'Unexpected child exit {p.returncode}: {err[:1000]}')
    return json.loads(out) if out else {}


def require(test,msg):
    if not test:
        raise RuntimeError(msg)


def exercise(root):
    j=Journal(root/'broker')
    first=j.create('qa-restart','Aether cooperative draft')
    op=nonce()
    guard=launch('guardian',j,first)
    try:
        boot=time.monotonic()
        while time.monotonic() - boot < 10:
            if guard.poll() is not None:
                result(guard)
                raise RuntimeError('Guardian unavailable')
            if any(x['name']=='READY' for x in j.history(first)):
                break
            time.sleep(.025)
        else:
            raise RuntimeError('No authenticated Qt readiness')
        a=result(launch('client1',j,first,op=op),code=42)
        b=result(launch('client2',j,first,op=op))
        result(guard)
    finally:
        if guard.poll() is None:
            try:
                j.call(first,'CLOSE',timeout=3)
            except (Unconfirmed,Refused):
                pass
            guard.communicate(timeout=30)
    before=a['receipt']
    traces=[before,b['after'],b['fresh']]
    require(a['pid']!=b['pid'],'Controller identity did not change')
    require(len({r['op_id'] for r in traces})==3,'Stale liveness challenges')
    require(len({r['facts']['backend_id'] for r in traces})==1,'Guest was relaunched')
    require([r['facts']['clicks'] for r in traces]==[0,1,1],'Lost or duplicated action')
    require(before['facts']['png_sha256']!=b['fresh']['facts']['png_sha256'],'UI did not change')
    require(not before['facts']['note_sha256'] and b['after']['facts']['note_sha256']
            and b['after']['facts']['note_sha256']==b['fresh']['facts']['note_sha256'],
            'Saved note hash changed across recovery')
    require(b['duplicate']['op_id']==op and b['duplicate']['kind']=='SAVE','Bad retry receipt')
    hist=j.history(first)
    require([e['name'] for e in hist if e['op_id']==op]==['QUEUED','DISPATCHED','OBSERVED'],
            'Replayed a previously submitted operation')
    require(hist[-1]['name']=='CLOSED' and not list((j.root/'profiles').iterdir()),
            'Unconfirmed cleanup')
    require(j.reconcile(first)['observed']=='CLOSED','No valid final cleanup proof')
    rotated=j.create('qa-restart','Second disposable generation',previous=first)
    require(rotated.generation==2 and first.logical_id==rotated.logical_id and
            rotated.instance!=first.instance,'Invalid generation change')
    try:
        j.call(first,'PROBE',timeout=.08)
    except Refused:
        pass
    else:
        raise RuntimeError('Old generation not rejected')
    require(first.secret.encode() not in j.db.read_bytes(),'Secret in journal')
    return dict(status='PASS_CONTROL_RESTART_QT_ONLY',started_client_pid=a['pid'],
                recovered_client_pid=b['pid'],first_client_exit=42,guardian_exit=guard.returncode,
                stale_ticket_refused=True, new_generation=rotated.generation,history=hist,
                checks={'same_live_surface':True,'saved_once':True,'profile_removed':True},
                not_proven=['guardian re-adoption','guest restoration after guardian loss',
                'persistent secret vault','malicious same-user isolation','arbitrary app cleanup',
                'reboot or power-loss durability','independent OS desktops'])


if __name__=='__main__':
    if len(sys.argv)==2 and sys.argv[1] in ('guardian','client1','client2','crash-synthetic'):
        child(sys.argv[1])
    else:
        with tempfile.TemporaryDirectory(dir=HERE,prefix='.verify-') as tmp:
            print(json.dumps(exercise(Path(tmp)),indent=2))
