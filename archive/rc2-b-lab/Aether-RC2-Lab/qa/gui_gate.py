#!/usr/bin/env python3
"""Aether local acceptance gate for *cooperative Qt* surfaces, not OS desktops."""
from __future__ import annotations

import argparse
import concurrent.futures
from contextlib import ExitStack
from datetime import datetime, timezone
import hashlib
import io
import os
import json
from pathlib import Path
import platform
import secrets
import statistics
import sys
import time
import traceback

import psutil
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0,str(ROOT))
sys.dont_write_bytecode = True
now = time.monotonic_ns


class GateFailure(Exception):
    pass


def expect(ok, issue):
    if not ok:
        raise GateFailure(issue)


def rgb(string):
    return tuple(hashlib.sha256(string.encode()).digest()[:3])


def save_json(path, value):
    path.write_text(json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2)+'\n',encoding='utf-8')


def file_hashes():
    files = [HERE/'gui_gate.py', HERE/'qt_probe.py', HERE/'video_gate.py']
    for sub in ['graphics','runtime']:
        files.extend(sorted(p for p in (ROOT/sub).glob('*.py') if not p.name.startswith('test')))
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def verify_marker(raw, box_id, task, state):
    im = Image.open(io.BytesIO(raw)).convert('RGB')
    expect(im.size==(1024,640),f'bad image size: {im.size}')
    expect(im.getpixel((38,38)) == rgb(f'{box_id}/{task}'), 'foreign window marker')
    expected = rgb('{}:{}:{}'.format(state['text'],state['clicks'],state['slider']))
    expect(im.getpixel((86,38))==expected,'stale or foreign widget state')


def events(records, kind, widget=None):
    return [e for e in records if e['kind']==kind and (widget is None or e.get('widget')==widget)]


def validate_peer(records, before, challenge, start, finish):
    expected = before['text']+challenge
    expect(records, 'no peer events')
    expect([e['widget'] for e in events(records,'down')]==['button','entry'],'incorrect peer press sequence')
    expect([e['widget'] for e in events(records,'up')]==['button','entry'],'incorrect peer release sequence')
    expect(len(events(records,'clicked'))==1,'unexpected click total')
    expect(not events(records,'slid'),'peer slider was moved')
    keys = events(records,'key')
    expect(all(e['widget']=='entry' for e in keys),'keys reached wrong widget')
    expect(''.join(e['value'] for e in keys)==challenge,'unexpected keys/foreign input')
    edits = events(records,'edited')
    expect([e['text'] for e in edits]==[before['text']+challenge[:i+1] for i in range(len(challenge))],
           'missing or unexpected edit trajectory')
    last = records[-1]
    expect(last['text']==expected and last['clicks']==before['clicks']+1
           and last['slider']==before['slider'], 'peer final state mismatch')
    first = events(records,'down')[0]['t']
    end = edits[-1]['t']
    expect(start < first < end < finish, 'no causal overlap: peer did not click and type during drag')
    return {'first_down_ns':first, 'last_edit_ns':end, 'overlap_ms':(end-first)/1e6}


def validate_drag(records, before):
    downs,ups = events(records,'down'),events(records,'up')
    expect(len(downs)==len(ups)==1 and downs[0]['widget']==ups[0]['widget']=='slider',
           'drag did not consist of one slider press and release')
    expect(not events(records,'key') and not events(records,'clicked') and
           not events(records,'edited'), 'holder received peer actions')
    slides = events(records,'slid')
    moves = [e for e in events(records,'move','slider') if e['buttons']&1]
    expect(len(moves)>=2 and len(slides)>=2 and abs(slides[-1]['slider']-before['slider'])>=30,
           'drag did not change the real slider enough')
    expect(downs[0]['t'] < slides[0]['t'] < slides[-1]['t'] < ups[0]['t'],'bad drag ordering')
    expect(records[-1]['text']==before['text'] and records[-1]['clicks']==before['clicks'],
           'drag altered another control')
    return slides[0]['t'],slides[-1]['t']


def sample(label):
    children = {}
    for proc in psutil.Process().children(recursive=True):
        try:
            try:mem = proc.memory_full_info()
            except (psutil.AccessDenied,PermissionError):mem = proc.memory_info()
            cpu = proc.cpu_times()
            children[str(proc.pid)]={'born':proc.create_time(),'name':proc.name(),
                'rss':mem.rss, 'pss':getattr(mem,'pss',None),'uss':getattr(mem,'uss',None),
                'cpu_sec':cpu.user+cpu.system}
        except (psutil.NoSuchProcess, psutil.ZombieProcess):
            continue
    return {'label':label,'t':now(),'children':children}


def check_cleanup(children):
    leftovers = []
    for pid, born in children.items():
        try:
            p = psutil.Process(int(pid))
            if p.create_time()==born:
                leftovers.append(pid)
        except psutil.NoSuchProcess:
            pass
    return leftovers


class Probe:
    def __init__(self, i, task, box, output):
        self.index=i
        self.name='box-%02d'%i
        self.task=task
        self.box=box
        self.output=output
        self.stack=ExitStack()
        self.cu=None
        self.closed=False
        self.calls=[]
        self.log=None
        self.last=[]
        self.facts={'name':self.name,'box':str(box.id),'task':task,'calls':self.calls,'frames':[]}

    def start(self, Computer, canary, peer, mode):
        t=now()
        self.box.start()
        self.log=Path(self.box.env['HOME'])/'probe-events.jsonl'
        self.facts['box_start_ms']=(now()-t)/1e6
        save_json(self.log.parent/'probe-input.json',
                  {'identity':str(self.box.id),'canary':str(canary),'peer':str(peer)})
        t=now()
        self.cu=self.stack.enter_context(Computer(self.box,qt_factory=str(HERE/'qt_probe.py')))
        self.facts['describe']=self.cu.describe()
        ready=self.read()[-1]
        self.facts['pid']=self.cu.pid
        self.facts['app_pid']=ready['pid']
        posture=events(self.last,'posture')[0]
        self.facts['posture']=posture
        expect(posture['home_read'] and posture['home_write'] and
               (self.log.parent/'probe-output.txt').read_text()==self.box.id,'own profile unavailable')
        expect(posture['no_ambient_display'] and not posture['supervisor_env_visible'],
               'inherited supervisor identity or display')
        expect(posture['supervisor_canary_visible']==(mode=='trusted-process')
               and posture['peer_canary_visible']==(mode=='trusted-process'),
               'unexpected external canary visibility')
        self.facts['worker_ready_ms']=(now()-t)/1e6
        self.capture('initial')

    def read(self):
        rows=self.log.read_bytes().split(b'\n')[:-1]
        self.last=[json.loads(row) for row in rows]
        expect(self.last,'empty app log')
        expect(all(r['box']==str(self.box.id) and r['task']==self.task and
                   r['pid']==self.last[0]['pid'] for r in self.last),'cross-box app log')
        expect(all(a['t']<=b['t'] for a,b in zip(self.last,self.last[1:])), 'invalid app clock order')
        return self.last

    def checkpoint(self):
        if self.log and self.log.is_file():
            (self.output/f'{self.name}.jsonl').write_bytes(self.log.read_bytes())

    def call(self, op, *args, **kwargs):
        t=now()
        try:
            return getattr(self.cu,op)(*args,**kwargs)
        finally:
            self.calls.append({'op':op,'start_ns':t,'end_ns':now()})

    def capture(self, label):
        data=self.call('screen_png')
        image=f'{self.name}-{label}.png'
        (self.output/image).write_bytes(data)
        state=self.read()[-1]
        self.facts['frames'].append({'file':image,'sha256':hashlib.sha256(data).hexdigest(),
              'marker_state':{k:state[k] for k in ('text','clicks','slider')},'captured_ns':now()})
        verify_marker(data,self.box.id,self.task,state)

    def interact(self, token):
        self.call('click',914,198)
        self.call('click',780,198)
        self.call('type_text',token,interval=.012)

    def close(self):
        if self.closed:return
        try:
            self.stack.close()
        finally:
            try:
                self.checkpoint()
            finally:
                try:
                    self.box.stop()
                finally:
                    self.box.destroy()
                    self.closed=True


def cycle(probes,holder,seq,duration):
    peers=[p for p in probes if p is not holder]
    past={p:p.read()[:] for p in probes}
    x,y=past[holder][-1]['grip']
    new_x=850 if x<500 else 180
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(probes)) as pool:
        drag=pool.submit(holder.call,'drag',x,y,new_x,y,duration=duration)
        deadline=time.monotonic()+max(3,duration+1)
        while not events(holder.read()[len(past[holder]):],'slid'):
            if drag.done():
                drag.result()
                raise GateFailure('drag finished before any live slider movement')
            expect(time.monotonic()<deadline, 'no application-side slider movement')
            time.sleep(.004)
        # Only disclose fresh tokens once the other app's real slider changed.
        generated=now()
        challenges={p:chr(97+p.index%26)+secrets.token_hex(3) for p in peers}
        jobs=[pool.submit(p.interact, challenges[p]) for p in peers]
        for job in jobs: job.result(timeout=max(8,duration+1))
        drag.result(timeout=max(8,duration+1))
    rows={p:p.read()[len(past[p]):] for p in probes}
    start,end=validate_drag(rows[holder],past[holder][-1])
    expect(start<generated<end, 'challenge issued outside observed slider movement')
    result={'cycle':seq,'holder':holder.name,'first_slide_ns':start,'last_slide_ns':end,
            'challenge_ns':generated,'peers':{}}
    for peer in peers:
        expected=challenges[peer]
        overlap=validate_peer(rows[peer],past[peer][-1],expected,start,end)
        overlap['challenge']=expected
        result['peers'][peer.name]=overlap
    common_first=max(v['first_down_ns'] for v in result['peers'].values())
    common_last=min(v['last_edit_ns'] for v in result['peers'].values())
    result['all_peers_overlap_ms']=(common_last-common_first)/1e6
    expect(common_last>common_first,'peers acted serially')
    expect(any(common_first<event['t']<common_last for event in events(rows[holder],'slid')),
           'holder made no slider progress inside the common peer interval')
    for p in probes:
        p.capture(f'cycle-{seq:02d}')
        p.checkpoint()
    return result


def summarize(report):
    durations={}
    for box in report['computers']:
        for c in box['calls']:
            durations.setdefault(c['op'],[]).append((c['end_ns']-c['start_ns'])/1e6)
    report['operation_ms']={k:{'n':len(v),'median':statistics.median(v),'max':max(v)}
                            for k,v in durations.items()}
    for sample_ in report['samples']:
        rows=sample_['children'].values()
        for key in ('pss','uss','rss','cpu_sec'):
            sample_[key]=sum(r[key] for r in rows) if all(r[key]!=None for r in rows) else None


def run(out, n, rounds, duration, mode, record):
    out.mkdir(parents=True,exist_ok=False,mode=0o700)
    rid=secrets.token_hex(5)
    report={'run':rid,'utc':datetime.now(timezone.utc).isoformat(),'timebase':'CLOCK_MONOTONIC ns on one host',
            'platform':platform.platform(),'python':platform.python_version(),'n':n,'rounds':rounds,
            'duration_s':duration,'backend':'qt-offscreen','status':'FAIL','source':file_hashes(),
            'computers':[],'samples':[],'cycles':[],'cleanup_errors':[],
            'not_proven':['OS desktop','hostile-process isolation','browser','independent OS seats',
                          'GPU usage','recording overhead','stable capacity','crash recovery','live LLM agents']}
    report['record_fps']=record
    report['isolation']=mode
    report['supervisor_namespaces']={k:os.readlink('/proc/self/ns/'+k) for k in ('pid','mnt','ipc','net','uts','user')}
    probes=[]
    sampled={}
    def snap(label):
        s=sample(label)
        report['samples'].append(s)
        sampled.update({pid:c['born'] for pid,c in s['children'].items()})
    try:
        from runtime import Fleet, StaleLease
        from graphics import Computer
        opts={'trusted_payloads':[HERE/'qt_probe.py']} if mode=='offline' else {}
        fleet=Fleet(root=out/'private-fleet',isolation=mode,**opts)
        os.environ['AETHER_QA_SENTINEL']='only-for-fixture-'+rid
        canary=out/'supervisor-canary.txt'
        canary.write_text(rid)
        snap('baseline')
        for i in range(n):
            task=f'probe-{i:02d}-{rid}'
            t=now()
            box=fleet.create(owner=f'qa-{i:02d}',task=task,backend='qt-offscreen',width=1024,height=640)
            p=Probe(i,task,box,out)
            p.facts['create_ms']=(now()-t)/1e6
            probes.append(p)
            report['computers'].append(p.facts)
            (box.path/'home'/'qa-canary.txt').write_text(str(box.id))
        for i,p in enumerate(probes):
            peer=probes[(i+1)%len(probes)].box.path/'home'/'qa-canary.txt'
            expect(peer.is_file() and canary.is_file(),'canary missing before launch')
            p.start(Computer,canary,peer,mode)
            snap(f'launched-{i+1}')
            try:fleet.attach(p.box.id,owner='not-the-owner')
            except StaleLease:p.facts['wrong_owner_rejected']=True
            else:raise GateFailure('mismatched owner accepted')
            expect(fleet.attach(p.box.id,p.box.owner,p.box.generation).id==p.box.id,
                   'right owner rejected')
        if mode=='offline':
            for k,host in report['supervisor_namespaces'].items():
                values={p.facts['posture']['namespaces'][k] for p in probes}
                expect(len(values)==n and host not in values,'missing independent '+k+' namespace')
        expect(len({p.facts['pid'] for p in probes})==n,'not independent GUI processes')
        expect(len({str(p.box.id) for p in probes})==n,'duplicate computer identities')
        expect(len({str(p.log.parent) for p in probes})==n,'shared HOME')
        expect(all(str(p.facts['pid']) in sampled for p in probes),'GUI process not observed')
        time.sleep(.25)
        snap('idle')
        if record:
            for p in probes:p.call('start_recording',fps=record)
        snap('challenge-start')
        for i in range(rounds*n):
            report['cycles'].append(cycle(probes,probes[i%n],i,duration))
            snap(f'cycle-{i}')
        snap('challenge-end')
        if record:
            from video_gate import validate_clip
            clips=[(p,p.call('stop_recording')) for p in probes]
            for p,m in clips:p.facts['recording']=validate_clip(m,p)
        snap('before-teardown')
        probes[0].close()
        destroyed=now()
        snap('after-first-destroy')
        expect(str(probes[0].facts['pid']) not in report['samples'][-1]['children'],
               'first worker still alive')
        for p in probes[1:]:
            old=p.read()[:]
            token='z'+secrets.token_hex(3)
            p.interact(token)
            observed=p.read()[len(old):]
            details=validate_peer(observed,old[-1],token,destroyed,now())
            details.update(challenge=token,destroyed_ns=destroyed)
            p.facts['post_destroy']=details
            p.capture('survivor')
        report['status']='PASS'
    except Exception as e:
        report['error']=f'{type(e).__name__}: {e}'
        (out/'error.txt').write_text(traceback.format_exc())
    finally:
        os.environ.pop('AETHER_QA_SENTINEL',None)
        snap('pre-cleanup')
        for p in reversed(probes):
            try:p.close()
            except Exception as e:report['cleanup_errors'].append(f'{p.name}: {e}')
        for _ in range(50):
            if not check_cleanup(sampled):break
            time.sleep(.02)
        snap('cleanup')
        report['remaining_pids']=check_cleanup(sampled)
        if report['remaining_pids'] or report['cleanup_errors']:report['status']='FAIL'
        report['source_after']=file_hashes()
        report['stable_source']=report['source_after']==report['source']
        if not report['stable_source']:report['status']='FAIL'
        summarize(report)
        save_json(out/'report.json',report)
        manifest={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir())
                  if p.is_file() and p.name!='sha256.json'}
        save_json(out/'sha256.json',manifest)
    print(report['status'],out,report.get('error',''), 'cycles:',len(report['cycles']),
          'cleanup:',report['remaining_pids'],report['cleanup_errors'])
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--record',type=int,default=0,help='optional fps per surface (e.g. 10)')
    parser.add_argument('--mode',choices=['offline','trusted-process'],default='offline')
    parser.add_argument('--n',type=int,default=2)
    parser.add_argument('--rounds',type=int,default=1)
    parser.add_argument('--duration',type=float,default=1.15)
    parser.add_argument('--out',type=Path,default=HERE/'results'/('qt-'+secrets.token_hex(4)))
    args=parser.parse_args()
    if args.n<2 or args.rounds<1 or not .5<=args.duration<=5:parser.error('n>=2, rounds>=1, duration .5..5s')
    raise SystemExit(run(args.out.resolve(),args.n,args.rounds,args.duration,args.mode,args.record))
