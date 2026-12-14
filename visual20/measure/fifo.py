"""Send a separate capture over the same public pipe during a held drag."""
import os,sys,json,time,tempfile,subprocess,base64,io
from pathlib import Path
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
from loop import callbacks,check_events,pin,now,ok,dump
from oracle import digest,load,verify,sha
from PIL import Image
src=Path(sys.argv[1]).resolve();sys.path.insert(0,str(src))
from seat import Client
dest=Path(sys.argv[2]).resolve()
if len(sys.argv)>3:
    c=Client();c.call('initialize',protocolVersion='2025-11-25',capabilities={},clientInfo={'name':'fifo','version':'1'})
    c.write('notifications/initialized',{},True)
    c.caps=c.tool('capabilities');g=c.caps['grant'];c.ref={k:g[k] for k in ('box_id','generation')}
    cat=load(here/'golden');out=[]
    last=0
    for i in range(6):
        target=(87,12)[i%2]
        tx=now();oid=f'fifo-{i}'
        drag=c.write('tools/call',dict(name='aether_drag',arguments={**c.ref,'op_id':oid,'visual':True,'duration_ms':120,'value':target}))
        time.sleep(.015)
        snap=c.write('tools/call',dict(name='aether_capture',arguments=c.ref));capture_sent=now()
        res=c.read(drag);rx=now()
        d=json.loads(res['content'][0]['text']);events=callbacks(d)
        check_events('drag',events,{'value':target})
        r=d['receipt'];v=d['visual']
        expected=dict(**c.ref,broker_id=c.caps['broker_id'],op_id=oid,action='drag',token=f'drag:{target}',previous_token=f'drag:{0 if i==0 else (12 if target==87 else 87)}',
                      saved_revision=0,after_sequence=last,tx_ns=tx,sample=d['sample'],event_ns=events[-1]['time_ns'])
        verify(v,r,expected,cat);verified=now();last=r['sequence']
        frame=c.read(snap);capture_rx=now()
        m=json.loads(frame['content'][0]['text']);png=base64.b64decode(c.image(frame),validate=True)
        im=Image.open(io.BytesIO(png));im.load()
        ok(m['last_receipt']==r and digest(im,'drag')==cat[f'drag:{target}'],'not final')
        verified_capture=now()
        down,up=events[0]['time_ns'],events[-1]['time_ns']
        ok(down<capture_sent<up<=v['rendered_ns']<=r['finished_ns']<=rx<=capture_rx,'capture timing')
        out.append(dict(i=i,tx=tx,capture_sent=capture_sent,drag_rx=rx,roi_verified=verified,full_rx=capture_rx,full_verified=verified_capture,
                      down=down,up=up,rendered_ns=v['rendered_ns'],events=events,receipt=r,capture=m,expected=expected,roi_sha=v['sha256']))
    dump(dest/'probe.json',out)
else:
    from authority import Authority
    dest.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        a=Authority(Path(tmp)/'fleet')
        try:
            e=a.issue('A')
            p=subprocess.Popen([sys.executable,'-I','-B',str(Path(__file__).resolve()),str(src),str(dest),'child'],stdin=e.stdin,stdout=e.stdout,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'})
            e.close();ok(p.wait(15)==0,'probe client')
        finally:
            dump(dest/'summary.json',dict(source=pin(src),cleanup=a.close()))
    rows=json.load(open(dest/'probe.json'))
    print('Same channel: send relative to down ms / ROI receive after release ms / full verified from start ms')
    for z in rows:print(*[round((z[m]-z[n])/1e6,3) for m,n in (('capture_sent','down'),('drag_rx','up'),('full_verified','tx'))])
