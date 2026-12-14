#!/usr/bin/env python3
"""One interactive participant. No automatic actions before a human/model decision."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import select
import sys
import time
import traceback
from prepare import location, ROLES

now=time.monotonic_ns


def atomic(path, data):
    temp=path.with_suffix('.part')
    temp.write_text(json.dumps(data,indent=2)+'\n')
    temp.replace(path)


def check(ok, why):
    if not ok:raise RuntimeError(why)


def choose(role):
    if not select.select([sys.stdin],[],[],420)[0]:raise TimeoutError('waiting for operator')
    choice=json.loads(sys.stdin.readline().strip())
    check(isinstance(choice,dict) and len(choice)==1,'one action required')
    if role=='slider':
        x=choice.get('target')
        check(type(x)==int and 72<=x<=92,'expected target 72..92')
    if role=='editor':
        x=choice.get('word')
        check(isinstance(x,str) and re.fullmatch('[a-z]{5,9}',x),'expected 5..9 lowercase letters')
    if role=='clicker':
        x=choice.get('clicks')
        check(type(x)==int and 3<=x<=6,'expected clicks 3..6')
    return choice


def participate(run,role):
    root=location(run)
    spec=json.loads((root/'campaign.json').read_text())
    owner=spec['assignments'][role]
    base=root/'pinned'
    for rel,digest in spec['source'].items():
        check(hashlib.sha256((base/rel).read_bytes()).hexdigest()==digest, 'pinned source drift')
    sys.path[:0]=[str(base),str(base/'qa')]
    sys.dont_write_bytecode=True
    from runtime import Fleet
    from graphics import Computer
    from gui_gate import events, verify_marker
    from video_gate import validate_clip
    from types import SimpleNamespace
    out=root/role
    out.mkdir(exist_ok=False,mode=0o700)
    task=role+'-'+run
    offset=time.time_ns()-now()
    record=dict(run=run,role=role,agent=owner,task=task,status='FAIL',
                boot=hashlib.sha256(Path('/proc/sys/kernel/random/boot_id').read_bytes()).hexdigest()[:16],
                clock_offset_ns=offset, controller_start_ns=now(),host_pid=os.getpid())
    def publish(name, data):atomic(out/(name+'.json'),data)
    def wait_for(name,mark,timeout=420):
        path=root/name/(mark+'.json')
        deadline=time.monotonic()+timeout
        while not path.is_file():
            if any((root/r/'failed.json').is_file() for r in ROLES):raise RuntimeError('peer signalled failure')
            if time.monotonic()>deadline:raise TimeoutError('barrier '+name+' '+mark)
            time.sleep(.004)
        return json.loads(path.read_text())
    home=None
    box=None
    try:
        factory=base/'qa'/'qt_probe.py'
        fleet=Fleet(root=out/'fleet',isolation='offline',trusted_payloads=[factory])
        box=fleet.create(owner=owner,task=task,width=1024,height=640)
        box.start()
        record['box']=box.id
        home=box.path/'home'
        path=home/'probe-events.jsonl'
        def readlog():
            return [json.loads(row) for row in path.read_bytes().split(b'\n')[:-1]]
        def report_when(fn,kind,signal):
            with ThreadPoolExecutor(max_workers=1) as work:
                future=work.submit(fn)
                deadline=time.monotonic()+6
                while not events(readlog(),kind):
                    if future.done():
                        future.result()
                        raise RuntimeError('action finished without event '+kind)
                    if time.monotonic()>deadline:raise TimeoutError('no '+kind)
                    time.sleep(.004)
                publish(signal,{'event_ns':events(readlog(),kind)[0]['t']})
                future.result(timeout=10)
        with Computer(box,qt_factory=factory) as cu:
            desc=cu.describe()
            record['description']=desc
            def capture(name):
                raw=cu.screen_png()
                (out/(name+'.png')).write_bytes(raw)
                verify_marker(raw,box.id,task,readlog()[-1])
            capture('before')
            request={'slider':'{"target": integer 72..92}', 'editor':'{"word": "5..9 lowercase letters"}',
                     'clicker':'{"clicks": integer 3..6}'}[role]
            print(json.dumps(dict(role=role,agent=owner,box=box.id,task=task,initial=readlog()[-1],
                                  screenshot=str(out/'before.png'),submit=request)),flush=True)
            choice=choose(role)
            record['choice']=choice
            publish('ready',dict(box=box.id,agent=owner,role=role,choice=choice,at=now()))
            print('Action accepted. Waiting for the three participants.',flush=True)
            for r in ROLES:wait_for(r,'ready')
            record['barrier_ns']=now()
            cu.start_recording(fps=10)
            publish('recording',{'start_ns':now()})
            for r in ROLES:wait_for(r,'recording',20)
            def centre(widget):
                x,y,w,h=desc['rects'][widget]
                return x+w//2,y+h//2
            if role=='slider':
                sx,sy=readlog()[-1]['grip']
                x,_,width,_=desc['rects']['slider']
                tx=round(x+7+(width-15)*choice['target']/100)
                report_when(lambda:cu.drag(sx,sy,tx,sy,duration=4.0),'slid','motion')
            elif role=='editor':
                wait_for('slider','motion',8)
                cu.click(*centre('entry'))
                token=choice['word']+spec['challenge']
                report_when(lambda:cu.type_text(token,interval=.15),'edited','editing')
            else:
                wait_for('editor','editing',8)
                time.sleep(.12)
                for _ in range(choice['clicks']):
                    cu.click(*centre('button'))
                    time.sleep(.185)
            publish('finished',{'at':now()})
            for r in ROLES:wait_for(r,'finished',15)
            capture('after')
            recording=cu.stop_recording()
            record['recording']=validate_clip(recording,SimpleNamespace(box=box,task=task,output=out,name='interaction'))
            record['last']=readlog()[-1]
            record['status']='OPERATION_COMPLETE'
    except BaseException as error:
        record['error']=str(error)
        publish('failed',{'reason':str(error)})
        (out/'failure.txt').write_text(traceback.format_exc())
    finally:
        if home and (home/'probe-events.jsonl').is_file():
            (out/'events.jsonl').write_bytes((home/'probe-events.jsonl').read_bytes())
        if box:
            box.destroy()
            record['destroyed']=not box.path.exists() and not fleet.list()
        record['clock_end_offset_ns']=time.time_ns()-now()
        publish('result',record)
        index={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir()) if p.is_file()
               and p.name!='failure.txt'}
        publish('sha256',index)
    receipt=dict(role=role,box=record.get('box'),choice=record.get('choice'),status=record['status'],
                 result_hash=index['result.json'],error=record.get('error'))
    print(json.dumps(receipt),flush=True)
    return 0 if record['status']=='OPERATION_COMPLETE' else 1


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('run')
    ap.add_argument('role',choices=ROLES)
    args=ap.parse_args()
    raise SystemExit(participate(args.run,args.role))
