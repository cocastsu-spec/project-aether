"""Developer, wire-to-event smoke. This is not the independent benchmark."""
from pathlib import Path
import json, os, sys, time, subprocess, hashlib, statistics, threading, math
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
here = Path(__file__).resolve().parent
root = (here / sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from authority import Authority
from seat import Client
clock=time.monotonic_ns

class ClockClient(Client):
    def write(self,method,params,notification=False):
        msg=dict(jsonrpc="2.0",method=method,params=params)
        if not notification:
            self.seq+=1
            msg['id']=self.seq
        raw=json.dumps(msg).encode()+b'\n'
        self.start_ns=clock()
        sys.stdout.buffer.write(raw)
        sys.stdout.buffer.flush()
        return self.seq

def worker():
    def log(row):
        print(json.dumps(row), file=sys.stderr,flush=True)
    a=ClockClient()
    a.call('initialize',protocolVersion='2025-11-25',capabilities={},clientInfo={'name':'perf-check','version':'1'})
    a.write('notifications/initialized',{},True)
    a.caps=a.tool('capabilities'); g=a.caps['grant']; seat=g['seat']
    a.ref={k:g[k] for k in ['generation','box_id']}
    log({'ready':seat,'client_pid':os.getpid(),'box':g['box_id']})
    with os.fdopen(int(os.environ['BARRIER']),'r') as f:
        txt=''; save=0; slider=0; last_saved=''; seq=0
        for raw in f:
            plan=json.loads(raw)
            if plan=='end': break
            action=plan['action']; goal=plan['ns']
            p={}
            if action=='click': p={'target':plan['target']}
            elif action=='type':
                p={'text':seat}; txt+=seat
            elif action=='drag':
                slider=85 if slider==0 else 0
                p={'duration_ms':120,'value':slider}
            if action=='click' and p['target']=='button':
                save+=1
                last_saved=txt+'\n'
            seq+=1
            time.sleep(max(0,(goal-clock())/1e9))
            result=a.do(action,f'{seat}{seq}',**p)
            end=clock()
            assert result['text']==txt and result['save_clicks']==save and result['slider']==slider
            assert result['box_id']==g['box_id'] and result['generation']==g['generation']
            events=[e for e in result['events'] if e['time_ns']>=a.start_ns]
            match=lambda e: e['kind']=='press' if action=='click' else (e['kind'] in ('input','key') and e.get('text')==seat if action=='type' else e['kind']=='move' and e['buttons']&1 and e['x']!=events[0]['x'])
            actual=next(e for e in events if match(e))
            rec=result['receipt']
            assert a.start_ns<=rec['accepted_ns']<=rec['started_ns']<=actual['time_ns']<=rec['finished_ns']<=end
            sample={'seat':seat,'action':action,'send_ns':a.start_ns,'ack_ns':end,'event':actual,'receipt':rec,
                    'send_to_app_ms':(actual['time_ns']-a.start_ns)/1e6,'send_to_reply_ms':(end-a.start_ns)/1e6,
                    'send_to_actor_ms':(rec['started_ns']-a.start_ns)/1e6,
                    'expected':last_saved,'box':g['box_id'],'first':events[0],'last':events[-1]}
            if action=='drag':
                assert events[0]['kind']=='press' and events[-1]['kind']=='release'
                sample['held_ms']=(events[-1]['time_ns']-events[0]['time_ns'])/1e6
                sample['moves']=sum(e['kind']=='move' for e in events)
                sample['first_offset_px']=abs(actual['x']-events[0]['x'])
            log(sample)

if len(sys.argv)>=3 and sys.argv[2]=='child':
    worker()
    raise SystemExit(0)

def run(out):
    with TemporaryDirectory(dir=here/'runs') as td:
        auth=Authority(Path(td)/'fleet')
        samples=[]; workers={}
        try:
            for seat in 'ABC':
                ends=auth.issue(seat)
                r,w=os.pipe()
                try:
                    proc=subprocess.Popen(['/usr/bin/python3','-I','-B',__file__,str(root),'child'],pass_fds=(r,),stdin=ends.stdin,stdout=ends.stdout,stderr=subprocess.PIPE,env={'LANG':'C.UTF-8','PATH':'/usr/bin:/bin','BARRIER':str(r)})
                finally:
                    os.close(r);ends.close()
                workers[seat]=(w,proc)
            for s,(w,proc) in workers.items():
                row=json.loads(proc.stderr.readline())
                assert row['ready']==s and row['client_pid']==proc.pid
            def exchange(ops,i):
                call=clock()+3_000_000
                for s,(w,_) in workers.items():
                    os.write(w,json.dumps(dict(ops[s],ns=call)).encode()+b'\n')
                records={}
                for s,(_,proc) in workers.items():
                    line=proc.stderr.readline()
                    if not line.startswith(b'{'):raise RuntimeError((line+proc.stderr.read()).decode())
                    row=json.loads(line)
                    assert row['seat']==s
                    if row['expected']:
                        content=(auth.broker.root/row['box']/'home'/'work-note.txt').read_bytes()
                        assert content==row['expected'].encode()
                    records[s]=row
                    row['round']=i
                if i>=0 and {v['action'] for v in records.values()}=={'drag'}:
                    first=max(r['event']['time_ns'] for r in records.values())
                    last=min(r['last']['time_ns'] for r in records.values())
                    assert first<last
                    for r in records.values():r['common_motion_ms']=(last-first)/1e6
                if i>=0: samples.extend(records.values())
            for n in range(-3,int(sys.argv[3])):
                exchange({s:{'action':'click','target':'entry'} for s in 'ABC'},-1)
                exchange({s:{'action':'type'} for s in 'ABC'},n)
                exchange({s:{'action':'click','target':'button'} for s in 'ABC'},n)
                exchange({s:{'action':'drag'} for s in 'ABC'},n)
        finally:
            for s,(w,_) in workers.items(): os.close(w)
            for s,(_,proc) in workers.items(): assert proc.wait(timeout=10)==0
            cleanup=auth.close()
        stats={}
        for action in ('click','type','drag'):
            a=[s for s in samples if s['action']==action]
            series={}
            for key in ['send_to_app_ms','send_to_reply_ms','send_to_actor_ms']+(['held_ms','common_motion_ms','first_offset_px','moves'] if action=='drag' else []):
                nums=sorted(s[key] for s in a)
                series[key]={f'p{q}':round(nums[math.ceil(len(nums)*q/100)-1],4) for q in (50,95,99)}
                series[key]['min']=round(nums[0],4)
            stats[action]={'n':len(a),**series}
        summary={'manifest':hashlib.sha256((root/'SOURCE.sha256').read_bytes()).hexdigest(),'scope':'3 real scripted MCP child processes and separate offline Qt note apps, paired action, warm, not general desktop','cleanup':cleanup,'stats':stats}
        out.write_text(json.dumps(dict(summary,samples=samples),indent=2,ensure_ascii=False))
        print(json.dumps(summary,indent=2))
run(here/'runs'/sys.argv[2])
