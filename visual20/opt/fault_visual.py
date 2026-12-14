"""Visual UNKNOWN/revoke exercise using three separate stdio pairs.
One test driver, not three autonomous models; timing is not benchmarked.
"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib, json, os, sys, tempfile, time
here=Path(__file__).resolve().parent;source=here/'candidate'
sys.path[:0]=[str(here),str(source)]
from authority import Authority
from seat import Client
from pixel_client import PixelGate,sha,need
base=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]).resolve()
class Wire(Client):
    def __init__(self,e):
        super().__init__()
        self.r=os.fdopen(e.stdin,'rb');self.w=os.fdopen(e.stdout,'wb')
        self.call("initialize",protocolVersion="2025-11-25",capabilities={},clientInfo={"name":"failure-proof","version":"1"})
        self.write("notifications/initialized",{},True)
        self.caps=self.tool('capabilities');g=self.caps['grant'];self.seat=g['seat']
        self.ref={k:g[k] for k in ('box_id','generation')}
        self.gate=PixelGate(broker_id=self.caps['broker_id'],**self.ref)
        self.refs={r['op_id']:r['rgba_sha256'] for r in json.loads((base/f'baseline-{self.seat}.json').read_bytes())['rows']}
    def write(self,method,params,notification=False):
        msg=dict(jsonrpc="2.0",method=method,params=params)
        if not notification:self.seq+=1;msg['id']=self.seq
        self.w.write(json.dumps(msg).encode()+b'\n');self.w.flush()
        return self.seq
    def read(self,expected,invalid=False):
        raw=self.r.readline(2<<20);obj=json.loads(raw)
        need(obj['id']==expected and obj['jsonrpc']=='2.0','bad reply')
        return obj['result']
    def close_pair(self):self.w.close();self.r.close()
    def visual(self,action,ident,revision,**kwargs):
        t=time.monotonic_ns();d=self.do(action,ident,**kwargs,visual=True)
        p=self.gate.verify(d,action=action,op_id=ident,target=kwargs.get('target'),
                           sent_ns=t,revision=revision,expected_sha256=self.refs[ident])
        return dict(receipt=d['receipt'],revision=revision,sha256=sha(p.rgba))
with tempfile.TemporaryDirectory(dir=here/'runs') as tmp:
    auth=Authority(Path(tmp)/'f',test_worker_exit=True)
    clients={};proof={'manifest':sha((source/'SOURCE.sha256').read_bytes())}
    try:
        for s in 'ABC': clients[s]=Wire(auth.issue(s))
        home=lambda s:auth.broker.root/clients[s].ref['box_id']/'home'
        def prepare(s):
            c=clients[s]
            # Setup focus is not a visual assertion: an already-focused
            # entry can have a different caret blink phase after serial launch.
            setup=c.do('click','focus',target='entry')
            need('visual' not in setup and setup['focus']=='entry','bad preparation')
            return [setup['receipt'],c.visual('type','first',0,text='Qt '+s)]
        with ThreadPoolExecutor(3) as pool: proof['prepare']=dict(zip('ABC',pool.map(prepare,'ABC')))
        victim='B';c=clients[victim]
        (home(victim)/'.arm').touch(exist_ok=False)
        lost=c.tool('click',**c.ref,op_id='save',visual=True,target='button',error='outcome_unknown')
        receipt=c.tool('receipt',op_id='save')['receipt']
        need('visual' not in lost and lost['receipt']==receipt and receipt['state']=='UNKNOWN','false success')
        need(c.inventory()['quarantined'],'not quarantined')
        denied=c.tool('type',**c.ref,op_id='probe',text='blocked',visual=True,error='quarantined')
        need('visual' not in denied,'post-fault pixels')
        actor=auth.broker._actors[c.ref['box_id']]
        code=actor.app._child.wait(timeout=5)
        exited=json.loads((home(victim)/'.exit').read_bytes())
        need(code==73 and receipt['started_ns']<=exited['save_callback_ns']<=receipt['finished_ns'],'invalid fixture')
        proof['fault']=dict(outcome=lost,exit_code=code,blocked=denied,worker=exited)
        with ThreadPoolExecutor(2) as pool:
            proof['peers']=dict(zip('AC',pool.map(lambda s:clients[s].visual('click','save',1,target='button'),'AC')))
        proof['files']={}
        for s in clients:
            raw=(home(s)/'work-note.txt').read_bytes()
            need(raw==('Qt '+s+'\n').encode(),'wrong bytes')
            proof['files'][s]={'bytes':len(raw),'sha256':sha(raw)}
        need(proof['files'][victim]['sha256']==exited['sha256'],'write mismatch')
    finally:
        for c in clients.values():c.close_pair()
        for s in auth.sessions.values():s.closed.wait(15)
        proof['cleanup']=auth.close()
    need(all(s.scope.revoked and s.final['state']=='destroyed' for s in auth.sessions.values()),'not retired')
    cl=proof['cleanup'];need(not cl['profiles'] and not cl['ledger']['active_entries'] and not cl['cleanup_pending'],'leak')
    proof['status']='PASS_OFFLINE_QT_ONLY'
    with out.open('x') as f:json.dump(proof,f,ensure_ascii=False,indent=2)
    print(proof['status'])
