"""Executable local example of pixel-gated next commands; not a p95 benchmark.
Run after prove.py with an independent reference directory. No shared display.
"""
from pathlib import Path
import base64, hashlib, json, os, subprocess, sys, tempfile, time
here=Path(__file__).resolve().parent; root=here/'candidate'
sys.path[:0]=[str(here),str(root)]
from pixel_client import PixelGate,sha,need
from seat import Client
references=Path(sys.argv[1]).resolve();dst=Path(sys.argv[2]).resolve()
clock=time.monotonic_ns
class Logged(Client):
    def write(self,method,params,notification=False):
        msg=dict(jsonrpc="2.0",method=method,params=params)
        if not notification:self.seq+=1;msg["id"]=self.seq
        body=json.dumps(msg).encode()+b"\n"
        self.start=clock()
        sys.stdout.buffer.write(body)
        sys.stdout.buffer.flush()
        self.sent=clock()
        return self.seq
def child():
    c=Logged()
    c.call("initialize",protocolVersion="2025-11-25",capabilities={},clientInfo={"name":"visual-loop","version":"1"})
    c.write("notifications/initialized",{},True)
    c.caps=c.tool('capabilities');g=c.caps['grant'];s=g['seat']
    c.ref={k:g[k] for k in ('box_id','generation')}
    refs=json.loads((references/f'baseline-{s}.json').read_bytes())
    need(len(refs['rows'])==7 and refs['seat']==s,"wrong visual reference")
    oracle={r['op_id']:r['rgba_sha256'] for r in refs['rows']}
    gate=PixelGate(broker_id=c.caps['broker_id'],**c.ref)
    context=base64.b64decode(c.tool('capture',**c.ref),validate=True)
    cold=dict(sent=c.start,decoded=clock(),sha256=sha(context))
    c.do('click','prepare',target='entry')
    fd=int(os.environ['BARRIER'])
    print("ready",file=sys.stderr,flush=True)
    need(os.read(fd,1)==b'!',"cancelled")
    steps=[
        ('first','type',dict(text='Qt '+s),0),('save','click',dict(target='button'),1),
        ('drag','drag',dict(value=87,duration_ms=120),1),('focus2','click',dict(target='entry'),None),
        ('unicode','type',dict(text=' Đã lưu'),1),('save2','click',dict(target='button'),2),
        ('finish','click',dict(target='entry'),None)]
    # The next write cannot run before a successful pixel check. The op ID
    # also contains a short commitment to the preceding fresh frame binding.
    log=[];prev="start"
    for label,action,args,revision in steps:
        op_id=label+'-'+prev
        d=c.do(action,op_id,**args,**({'visual':True} if revision is not None else {}))
        received=clock()
        row=dict(label=label,start_ns=c.start,sent_ns=c.sent,received_ns=received,receipt=d['receipt'])
        if revision is not None:
            result=gate.verify(d,op_id=op_id,action=action,target=args.get('target'),
                               sent_ns=c.start,revision=revision,expected_sha256=oracle[label])
            checked=clock()
            prev=d['visual']['binding_sha256'][:20]
            row.update(expected=oracle[label],verified_ns=checked,pixel_rect=result.rect,
                       binding=d['visual']['binding_sha256'],sample=d['sample'],visual=d['visual'])
        else:prev='focused'
        log.append(row)
    for a,b in zip(log,log[1:]):
        if "verified_ns" not in a: continue
        need(a['verified_ns']<=b['start_ns']<=b['sent_ns']<=b['receipt']['accepted_ns'],"out of order")
        need(b['receipt']['op_id'].endswith(a['binding'][:20]),'no binding')
        a['next_command_flushed_ms']=(b['sent_ns']-a['start_ns'])/1e6
    record=dict(seat=s,ref=c.ref,pid=os.getpid(),broker=c.caps['broker_id'],cold=cold,log=log)
    (dst/f'{s}.json').write_text(json.dumps(record,indent=2,ensure_ascii=False))
    print("done",file=sys.stderr,flush=True)
    need(os.read(fd,1)==b'!',"cancelled")
if len(sys.argv)>3:child();raise SystemExit(0)
from authority import Authority
dst.mkdir(exist_ok=False)
with tempfile.TemporaryDirectory(dir=here/'runs') as td:
    a=Authority(Path(td)/'fleet');kids={};saved={};codes=[]
    try:
        for s in 'ABC':
            ends=a.issue(s);r,w=os.pipe()
            try:
                p=subprocess.Popen(['/usr/bin/python3','-I','-B',__file__,str(references),str(dst),'child'],
                     stdin=ends.stdin,stdout=ends.stdout,stderr=subprocess.PIPE,pass_fds=(r,),
                     env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','BARRIER':str(r)})
                kids[s]=p,w
            finally:os.close(r);ends.close()
        for p,w in kids.values():
            msg=p.stderr.readline()
            if msg!=b'ready\n':raise RuntimeError(msg+p.stderr.read())
        for p,w in kids.values():os.write(w,b'!')
        for s,(p,w) in kids.items():
            msg=p.stderr.readline()
            if msg!=b'done\n':raise RuntimeError(msg+p.stderr.read())
            g=a.sessions[s].scope.grant
            actual=(a.broker.root/g.box_id/'home'/'work-note.txt').read_bytes()
            need(actual==('Qt '+s+' Đã lưu\n').encode(),'file mismatch')
            saved[s]=sha(actual)
    finally:
        for p,w in kids.values():
            try:os.write(w,b'!')
            except BrokenPipeError:pass
            os.close(w);codes.append(p.wait(timeout=5))
        for session in a.sessions.values():session.closed.wait(15)
        cleanup=a.close()
    need(not any(codes) and not cleanup['profiles'] and not cleanup['ledger']['active_entries'],'leaks')
    result=dict(manifest=sha((root/'SOURCE.sha256').read_bytes()),status='PASS_DEMO_ONLY',
                client_exit=codes,cleanup=cleanup,files=saved)
    (dst/'summary.json').write_text(json.dumps(result,indent=2))
    print(result['status'])
