"""Single trusted issuer. A typed cooperative test app, never an open-ended shell."""
from pathlib import Path
import sys,time,threading,shutil,psutil,os,csv,io,platform
from concurrent.futures import ThreadPoolExecutor
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/'repaired')]
from protocol import *
from install import verify,provenance
now=time.monotonic_ns
def run(root,out,fake):
    verify(root);sys.path.insert(0,str(root))
    from runtime import Fleet,StaleLease
    from graphics import Computer
    check(fake==(not out.name.startswith('live')),'separate scripted and live directories')
    out.mkdir(exist_ok=False,mode=0o700)
    factory=HERE/'clock_check.py'
    d={t:out/t for t in S}
    for p in d.values():p.mkdir()
    box={};cu={};home={};kids={};audit={t:[] for t in S};req={};review={}
    report=dict(source=provenance(),scripted=fake,fixture_sha=sha(factory.read_bytes()),boxes={},wrong_owner_denied=[],results={})
    fleet=Fleet(out/'fleet',isolation='offline',trusted_payloads=[factory])
    def batch(fn):
        barrier=threading.Barrier(3,timeout=12)
        def one(t):barrier.wait();return fn(t)
        with ThreadPoolExecutor(max_workers=3) as executor:
            result=[executor.submit(one,t) for t in S]
            for future in result:future.result(timeout=18)
    def wait(name):
        deadline=time.monotonic()+480
        while not all((d[t]/name).exists() for t in S):
            check(time.monotonic()<deadline,'operator timeout on '+name)
            time.sleep(.12)
        return {t:read(d[t]/name) for t in S}
    def cmd(t,op,*args):
        started=now();data=getattr(cu[t],op)(*args)
        audit[t].append(dict(operation=op,arguments=list(args),start_ns=started,end_ns=now()))
        return data
    def point(t,key):
        x,y,w,h=report['boxes'][t]['rects'][key];return x+w//2,y+h//2
    def snap(t,stage):
        data=cmd(t,'screen_png');audit[t][-1].update(stage=stage,sha=sha(data));publish(d[t]/(stage+'.png'),data)
    def first(t):
        cmd(t,'click',*point(t,'entry'));check(cmd(t,'focused')=='entry','focus source')
        cmd(t,'type_text',req[t]['utc'],.018);cmd(t,'press','Ctrl+A');cmd(t,'press','Ctrl+C')
    def second(t):
        cmd(t,'click',*point(t,'destination'));check(cmd(t,'focused')=='destination','focus target')
        cmd(t,'press','Ctrl+V')
    def do_drag(t):
        x,y,w,h=report['boxes'][t]['rects']['slider']
        cmd(t,'drag',x+10,y+h//2,x+10+round((w-20)*req[t]['minutes']/100),y+h//2,.45)
        cmd(t,'click',*point(t,'button'));snap(t,'comparison')
    def confirm(t):
        item=review[t]
        check(item['seat']==t and item['context_sha']==sha((d[t]/'comparison.png').read_bytes()) and item['issued_ns']>audit[t][-1]['end_ns'],'wrong comparison context')
        expected=independent(t,req[t]['utc'],req[t]['minutes'])
        observed=item['seen'];same=[x[2] for x in expected]==observed
        raw=None
        if item['action']=='export' and same:
            cmd(t,'click',*point(t,'export'))
            raw=(home[t]/'clock-comparison.csv').read_bytes()
            publish(d[t]/'comparison.csv',raw)
            check(list(csv.reader(io.StringIO(raw.decode('utf8'))))==[['utc','zone','local_with_offset']]+expected,'export divergence')
        snap(t,'final');write(d[t]/'surface.json',cmd(t,'state'))
        result=dict(seat=t,ok=bool(raw) and same,independent=expected,observed=observed,elapsed=req[t]['minutes'],exported=bool(raw),sha256=sha(raw) if raw else None)
        report['results'][t]=result;write(d[t]/'result.json',result)
    try:
        for t in S:
            box[t]=fleet.create('operator-'+t,'Clock Check '+t).start();home[t]=box[t].path/'home'
            cu[t]=Computer(box[t],qt_factory=factory)
            report['boxes'][t]=dict(snapshot=box[t].snapshot(),**cu[t].describe())
        kids={p.pid:p.create_time() for p in psutil.Process().children(recursive=True)}
        for t in S:
            for u in S:
                if t==u:continue
                try:fleet.attach(box[t].id,'operator-'+u,1)
                except StaleLease:report['wrong_owner_denied'].append([u,t])
                else:raise RuntimeError('wrong owner accepted')
        batch(lambda t:snap(t,'start'))
        print('READY',out.name,flush=True)
        if fake:
            for t,stamp,minutes in [('A','2025-11-02 05:13',60),('B','2025-04-05 14:51',30),('C','2011-12-30 09:48',37)]:
                write(d[t]/'trial.json',plan(d[t],t,stamp,minutes))
        req=wait('trial.json')
        for t,q in req.items():
            valid(t,q['utc'],q['minutes'])
            check(q['seat']==t and q['issued_ns']>audit[t][-1]['end_ns'] and q['context_sha']==sha((d[t]/'start.png').read_bytes()),'stale input')
        batch(first);batch(lambda t:snap(t,'copied'));batch(second);batch(do_drag)
        print('COMPARE',out.name,flush=True)
        if fake:
            for t in S:
                exp=independent(t,req[t]['utc'],req[t]['minutes'])
                write(d[t]/'decision.json',choice(d[t],t,'export',exp[0][2],exp[1][2],'SCRIPTED smoke only: oracle supplied these values; not agent observations.'))
        review=wait('decision.json')
        batch(confirm);verify(root)
    except BaseException as err:
        write(out/'failure.json',{'error':str(err)});raise
    finally:
        for t,c in cu.items():c.close()
        for t,b in box.items():
            write(d[t]/'actions.json',audit[t])
            f=home[t]/'inputs.jsonl'
            if f.exists():shutil.copyfile(f,d[t]/'inputs.jsonl')
            for l in (b.path/'logs').glob('g*-p*.log'):
                if l.stat().st_size:shutil.copyfile(l,d[t]/'worker.log')
            b.destroy()
        fleet.close()
        left=[]
        for pid,at in kids.items():
            try:
                if psutil.Process(pid).create_time()==at:left.append(pid)
            except psutil.NoSuchProcess:pass
        report.update(tracked=len(kids),left=left,profiles=len(list((out/'fleet').iterdir())),live=fleet.list())
        write(out/'report.json',report)
        check(not left and not report['profiles'] and not report['live'],'cleanup failed')
    print('CLOSED',out.name,flush=True)
if __name__=='__main__':run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),'--smoke' in sys.argv[3:])
