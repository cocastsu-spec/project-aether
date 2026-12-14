"""Normal trusted Fleet and Computer APIs, three Qt processes, no host display or clipboard."""
from pathlib import Path
import sys,time,os,json,secrets,threading,shutil,psutil
from concurrent.futures import ThreadPoolExecutor
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from install import check,save,sha,provenance,verify
S='ABC';now=time.monotonic_ns
def run(root,d,plans=None):
    verify(root);sys.path.insert(0,str(root))
    from runtime import Fleet,StaleLease
    from graphics import Computer
    factory=HERE/'observer.py';d.mkdir(exist_ok=False,mode=0o700)
    report=dict(provenance=provenance(),fixture=sha(factory.read_bytes()),driver='programmed local threads' if not plans else 'mediated operator plans',
      setup={},denied=[],files={},captures={},operator_plans=plans)
    tokens={t:t+'-'+secrets.token_hex(7) for t in S} if not plans else {t:plans[t]['text'] for t in S}
    targets=dict(A=28,B=53,C=79) if not plans else {t:plans[t]['target'] for t in S}
    report.update(tokens=tokens,targets=targets)
    slots={};clients={};kids={};timeline=[];homes={}
    fleet=Fleet(d/'fleet',isolation='offline',trusted_payloads=[factory])
    try:
        for t in S:
            b=slots[t]=fleet.create('tester-'+t,'Isolation '+t,backend='qt-offscreen')
            b.start();homes[t]=b.path/'home'
            c=clients[t]=Computer(b,qt_factory=factory)
            spec=c.describe();check(spec['box_id']==b.id and spec['generation']==str(b.generation),'worker mismatch')
            report['setup'][t]=dict(snapshot=b.snapshot(),spec=spec,pid=c.pid)
        kids={p.pid:p.create_time() for p in psutil.Process().children(recursive=True)}
        for t in S:
            b=slots[t]
            for u in S:
                if u==t:continue
                try:fleet.attach(b.id,'tester-'+u,b.generation)
                except StaleLease:report['denied'].append(u+'→'+t)
                else:raise RuntimeError('wrong owner accepted')
        def command(t,op,*args):
            t0=now();result=getattr(clients[t],op)(*args)
            timeline.append(dict(seat=t,op=op,args=list(args),start_ns=t0,finish_ns=now()))
            return result
        def point(t,widget):
            x,y,w,h=report['setup'][t]['spec']['rects'][widget];return x+w//2,y+h//2
        def capture(t,label):
            dest=d/(t+'-'+label+'.png');meta=command(t,'screenshot',str(dest))
            meta['path']=dest.name;report['captures'][t+'-'+label]=meta
        def focus(t,n):
            command(t,'click',*point(t,n));check(command(t,'focused')==n,'wrong focus '+t+' '+n)
        def fill(t):
            focus(t,'entry');command(t,'type_text',tokens[t],.015)
            command(t,'press','Ctrl+A');command(t,'press','Ctrl+C')
        def paste(t):
            focus(t,'destination');command(t,'press','Ctrl+V')
            command(t,'hover',*point(t,'slider'))
        def drag(t):
            x,y,w,h=report['setup'][t]['spec']['rects']['slider']
            command(t,'drag',x+10,y+h//2,x+10+round((w-20)*targets[t]/100),y+h//2,.45)
        def finish(t):
            focus(t,'button');capture(t,'saved')
            report['files'][t]=command(t,'state')
        def phase(fn):
            gate=threading.Barrier(3,timeout=8)
            def one(t):gate.wait();return fn(t)
            with ThreadPoolExecutor(max_workers=3) as pool:
                res=[pool.submit(one,t) for t in S]
                for q in res:q.result(timeout=12)
        phase(lambda t:capture(t,'start'))
        phase(fill)
        phase(lambda t:capture(t,'copied'))
        phase(paste)
        phase(drag)
        phase(finish)
        report['actions_finished_ns']=now()
    finally:
        for t,c in clients.items():
            c.close()
        for t,b in slots.items():
            for fn in ('inputs.jsonl','comparison.json'):
                f=homes[t]/fn
                if f.is_file():shutil.copyfile(f,d/(t+'-'+fn))
            path=b.path
            shutil.copyfile(path/'logs/events.jsonl',d/(t+'-lifecycle.jsonl'))
            for log in (path/'logs').glob('g*-p*.log'):
                shutil.copyfile(log,d/(t+'-'+log.name))
            b.destroy()
            check(not path.exists(),'profile retained')
        fleet.close()
        remaining=[]
        for pid,created in kids.items():
            try:
                if psutil.Process(pid).create_time()==created:remaining.append(pid)
            except psutil.NoSuchProcess:pass
        for row in timeline:
            if row['op']=='screenshot':row['args']=[Path(row['args'][0]).name]
        report.update(remaining=remaining,tracked=len(kids),fleet_live=fleet.list(),profile_count=len(list((d/'fleet').iterdir())))
        save(d/'commands.json',sorted(timeline,key=lambda r:r['start_ns']));save(d/'report.json',report)
        check(not remaining and not report['fleet_live'] and not report['profile_count'],'cleanup')
    verify(root)
if __name__=='__main__':run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
