"""End-to-end integration proof; purposely not a latency benchmark.
Run baseline then candidate into the same new proof directory.
"""
from pathlib import Path
import os, sys, json, base64, copy, time, tempfile, subprocess, hashlib
from PyQt5.QtGui import QImage
here=Path(__file__).resolve().parent
name=sys.argv[1]; source=here/name; out=Path(sys.argv[2]).resolve()
sys.path[:0]=[str(here),str(source)]
from pixel_client import PixelGate,REGIONS,Unverified,sha,need
from seat import Client

def png_region(raw,rect):
    img=QImage.fromData(raw,"PNG")
    need((img.width(),img.height())==(1024,640),"full size")
    roi=img.copy(*rect).convertToFormat(QImage.Format_RGBA8888)
    return roi.constBits().asstring(rect[2]*rect[3]*4)

def check_rejections(args,result,gate):
    failed=[]
    for kind in ('generation','foreign','broker','op','sequence','unknown','revision',
                 'layout','clock','payload','wrong_effect','binding','receipt_missing'):
        d=copy.deepcopy(result);f=d['visual'];r=d['receipt'];opts=dict(args)
        if kind=='generation': f['generation']=0
        if kind=='foreign': f['box_id']='f'*32
        if kind=='broker': f['broker_id']='f'*32
        if kind=='op': f['op_id']='other'
        if kind=='sequence': f['sequence']+=1
        if kind=='unknown': r['state']='UNKNOWN'
        if kind=='revision': f['saved_revision']+=1
        if kind=='layout':f['rect'][0]+=1
        if kind=='clock':f['rendered_ns']=r['started_ns']-1
        if kind=='payload': f['data']=f['data'][:-8]
        if kind=='wrong_effect': opts['expected_sha256']='0'*64
        if kind=='binding':f['binding_sha256']='a'*64
        if kind=='receipt_missing':del d['receipt']
        try:gate.verify(d,**opts)
        except Unverified:failed.append(kind)
        else: raise RuntimeError('negative accepted: '+kind)
    return failed

def child():
    c=Client()
    c.call("initialize",protocolVersion="2025-11-25",capabilities={},clientInfo={"name":"visual-integration","version":"1"})
    c.write("notifications/initialized",{},True)
    c.caps=c.tool("capabilities");g=c.caps['grant'];seat=g['seat'];c.ref={k:g[k] for k in ('box_id','generation')}
    schema={r['name']:r['inputSchema'] for r in c.call('tools/list')['tools']}
    for k,v in schema.items():
        need(('visual' in v['properties'])==(name=='candidate' and k in ('aether_click','aether_type','aether_drag')),'catalog')
        need('visual' not in v['required'] and v['additionalProperties'] is False,'optional')
    gate=PixelGate(broker_id=c.caps['broker_id'],**c.ref)
    cold=base64.b64decode(c.tool('capture',**c.ref),validate=True)
    (out/f'{name}-{seat}-cold.png').write_bytes(cold)
    actions=[('focus','click',dict(target='entry'),0),('first','type',dict(text='Qt '+seat),0),
             ('save','click',dict(target='button'),1),('drag','drag',dict(value=87,duration_ms=120),1),
             ('focus2','click',dict(target='entry'),1),('unicode','type',dict(text=' Đã lưu'),1),
             ('save2','click',dict(target='button'),2)]
    rows=[]
    for ident,action,args,rev in actions:
        target=args.get('target');rect=REGIONS[action,target]
        expected=out/f'baseline-{seat}-{ident}.png'
        if name=='candidate':
            raw_reference=png_region(expected.read_bytes(),rect)
        sent=time.monotonic_ns()
        d=c.do(action,ident,**args,**({'visual':True} if name=='candidate' else {}))
        received=time.monotonic_ns()
        row=dict(op_id=ident,action=action,seat=seat,rect=rect,revision=rev,receipt=d['receipt'],sent=sent,received=received)
        need(d['saved_revision']==rev,"revision")
        if name=='candidate':
            verify_args=dict(op_id=ident,action=action,target=target,revision=rev,
                             sent_ns=sent,expected_sha256=sha(raw_reference))
            rejects=check_rejections(verify_args,d,gate) if ident=='save' else []
            pixels=gate.verify(d,**verify_args)
            need(raw_reference==pixels.rgba,'golden byte mismatch')
            try:gate.verify(d,**verify_args)
            except Unverified:rejects.append("stale_replay")
            else:raise RuntimeError('stale replay accepted')
            row.update(checked=time.monotonic_ns(),visual=d['visual'],sample=d['sample'],
                       rejects=rejects,reference=expected.name,reference_sha256=sha(raw_reference))
        # Fresh full-frame request is only a diagnostic after verification.
        raw=base64.b64decode(c.tool('capture',**c.ref),validate=True)
        full=out/f'{name}-{seat}-{ident}.png';full.write_bytes(raw)
        cropped=png_region(raw,rect)
        row.update(full=full.name,full_sha256=sha(raw),rgba_sha256=sha(cropped))
        if name=='candidate':
            need(pixels.rgba==cropped,'probe pixels != full PNG crop')
            row['exact_reference_and_png']=True
        rows.append(row)
    if name=='candidate':
        for bad in (False,1,'true',None):
            c.tool('click',**c.ref,op_id='invalid',target='button',visual=bad,invalid=True)
        c.tool('click',**c.ref,op_id='save2',target='button',visual=True,error='already_recorded')
        c.tool('click',**c.ref,op_id='save2',target='button',error='op_id_conflict')
        c.tool('click',box_id=c.ref['box_id'],generation=0,op_id='stale',target='button',visual=True,error='stale_generation')
        obs=c.tool('observe',**c.ref);need(obs['saved_revision']==2 and 'visual' not in obs,'extra write')
    save=dict(rows=rows,seat=seat,pid=os.getpid(),cold_sha256=sha(cold),ref=c.ref)
    (out/f'{name}-{seat}.json').write_text(json.dumps(save,ensure_ascii=False,indent=2))
    need(os.read(int(os.environ['FINISH']),1)==b'!','owner shutdown')

if len(sys.argv)>3:
    child();raise SystemExit()
from authority import Authority
if name=='baseline':out.mkdir(parents=True,exist_ok=False)
with tempfile.TemporaryDirectory(dir=here/'runs') as tmp:
    a=Authority(Path(tmp)/'fleet'); kids={}; facts={};errors=[]
    try:
        for seat in 'ABC':
            ends=a.issue(seat);r,w=os.pipe()
            try:
                p=subprocess.Popen(['/usr/bin/python3','-I','-B',__file__,name,str(out),'child'],
                      pass_fds=(r,),stdin=ends.stdin,stdout=ends.stdout,
                      env={'LANG':'C.UTF-8','PATH':'/usr/bin:/bin','FINISH':str(r)})
                kids[seat]=(p,w)
            finally:os.close(r);ends.close()
        for seat,(p,w) in kids.items():
            proof=out/f'{name}-{seat}.json';until=time.monotonic()+20
            while not proof.exists() and p.poll() is None and time.monotonic()<until:time.sleep(.01)
            need(proof.exists(),'child failed: '+seat)
            ref=a.sessions[seat].scope.grant
            path=a.broker.root/ref.box_id/'home'/'work-note.txt'; body=path.read_bytes()
            need(body==('Qt '+seat+' Đã lưu\n').encode(),'wrong saved bytes')
            facts[seat]=dict(disk_sha256=sha(body),bytes=len(body),box_id=ref.box_id)
            (out/f'{name}-{seat}.txt').write_bytes(body)
        if name=='candidate':
            for seat in 'ABC':
                scope=a.sessions[seat].scope
                for peer in 'ABC':
                    if peer==seat:continue
                    g=a.sessions[peer].scope.grant
                    result,_=scope.submit('click',box_id=g.box_id,generation=g.generation,
                                op_id='foreign'+peer,visual=True,target='button').result()
                    need(result=={'error':'unknown_box'},'foreign exposed')
                original=scope.allow
                try:
                    scope.allow=original-{'capture'}
                    g=scope.grant
                    result,_=scope.submit('click',box_id=g.box_id,generation=g.generation,
                                op_id='noCap',visual=True,target='button').result()
                    need(result=={'error':'permission_denied'},'missing capture')
                finally:scope.allow=original
    finally:
        for seat,(p,w) in kids.items():
            try:os.write(w,b'!')
            except BrokenPipeError:pass
            os.close(w)
            errors.append(p.wait(timeout=10))
        for s in a.sessions.values():s.closed.wait(15)
        cleanup=a.close()
    need(not any(errors) and not cleanup['profiles'] and not cleanup['ledger']['active_entries'] and not cleanup['cleanup_pending'],'cleanup')
    report=dict(build=name,pin=sha((source/'SOURCE.sha256').read_bytes()),facts=facts,children=errors,
                 cleanup=cleanup,checks_per_seat=7,foreign_denials=6 if name=='candidate' else 0,
                 no_capture_denials=3 if name=='candidate' else 0)
    (out/f'{name}-report.json').write_text(json.dumps(report,indent=2))
    print(name,report['pin'],'PASS',flush=True)
