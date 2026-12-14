"""Three offscreen boxes. No timing measurement. Independent, held-out whole-frame calibration."""
from pathlib import Path
import sys,json,io
sys.path.insert(0,str(Path(__file__).resolve().parent))
from wire import Wire,source,now,save,sha,must,OLD,NEW
from PIL import Image,ImageChops
import oracle
ORACLE='84c51d1dd2babfc9a1d7f3e62c130e4dc7e100495de730ffd0aaba9e65e6bcd1'
S='ABC'
prefix=dict(A='Lá-7Q',B='Lá-7O',C='Lá-7Q')
suffix=dict(A='-1',B='-1',C='-I')
target=dict(A=31,B=32,C=71)
def program(t):
    return [
     ('focus','click',dict(target='entry'),None),
     ('first','type',dict(text=prefix[t]),'type:'+prefix[t]),
     ('save1','click',dict(target='button'),'click:1'),
     ('entry1','click',dict(target='entry'),None),
     ('second','type',dict(text=suffix[t]),'type:'+prefix[t]+suffix[t]),
     ('save2','click',dict(target='button'),'click:2'),
     ('entry2','click',dict(target='entry'),None),
     ('move','drag',dict(value=target[t],duration_ms=120),'drag:'+str(target[t])),
     ('entry3','click',dict(target='entry'),None),
     ('repeat','drag',dict(value=target[t],duration_ms=120),'drag:'+str(target[t])),
    ]
def image(path):
    with Image.open(path) as im:
        must(im.size==(1024,640),'frame geometry')
        return im.convert('RGBA')
def cold(w,folder,tag):
    d,png=w.recv(w.start('capture'));filename=w.seat+'-'+tag+'.png'
    (folder/filename).write_bytes(png);w.log[-1]['file']=filename
    return image(folder/filename)
def launch(root,out,pin,work):
    import psutil
    must(source(root)==pin and sha(Path(oracle.__file__).read_bytes())==ORACLE,'source or oracle pin')
    sys.path.insert(0,str(root))
    from authority import Authority
    out.mkdir(mode=0o700,exist_ok=False)
    w={};kids={};audit=[]
    srv=Authority(out/'temporary',audit=audit.append)
    report=dict(pin=pin,oracle=ORACLE)
    try:
        for t in S:w[t]=Wire(srv,t)
        kids={q.pid:q.create_time() for q in psutil.Process().children(recursive=True)}
        must(len({w[t].ref['box_id'] for t in S})==3 and len({w[t].broker for t in S})==1,'bad scope')
        report['ids']={t:w[t].ref for t in S}
        work(out,w,report)
        must(source(root)==pin,'source drift')
        report['eof']=[]
        for t in 'BAC':
            w[t].close()
            report['eof'].append([t,srv.broker.status()['active_entries']])
        must(report['eof']==[['B',2],['A',1],['C',0]],'EOF')
        report['status']='PASS_QT_ONLY'
    finally:
        for x in w.values():x.ends.close()
        report['cleanup']=srv.close()
        left=[]
        for p,start in kids.items():
            try:
                if psutil.Process(p).create_time()==start:left.append(p)
            except psutil.NoSuchProcess:pass
        report.update(tracked=len(kids),left=left)
        save(out/'report.json',report)
        for name,rows in [('client',[r for v in w.values() for r in v.log]),('audit',audit)]:
            (out/(name+'.jsonl')).write_text(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in rows),encoding='utf8')
        must(not left and report['cleanup']['profiles']==report['cleanup']['ledger']['active_entries']==0 and not report['cleanup']['cleanup_pending'] and not (out/'temporary').exists(),'cleanup')
def preflight(out,w,r,visual=False):
    seen={};ctl={}
    for t in S:
        o=cold(w[t],out,'start');ctl[t]=sha(o.crop((43,92,979,200)).tobytes())
    must(len(set(ctl.values()))==3,'identity')
    for i in range(10):
        q={}
        for t in S:
            label,op,args,token=program(t)[i]
            q[t]=w[t].start(op,**args,op_id=label+'-'+t,**({'visual':True} if visual and token else {}))
        for t in S:
            label,op,args,token=program(t)[i]
            d=w[t].recv(q[t])[0]
            must(d['receipt']['state']=='OBSERVED' and d['text']==('' if not i else prefix[t] if i<=3 else prefix[t]+suffix[t]),'text')
            must(d['slider']==(target[t] if i>=7 else 0) and d['saved_revision']==(0 if i<2 else 1 if i<5 else 2),'effect')
            if op=='click' and args['target']=='button':
                must(w[t].note.read_bytes()==(d['text']+'\n').encode(),'save')
            im=cold(w[t],out,label)
            must(sha(im.crop((43,92,979,200)).tobytes())==ctl[t],'visual identity')
            if token:
                fp=oracle.digest(im,op)
                must(seen.setdefault(token,fp)==fp,'nondeterministic reference '+token)
    must(len(seen)==len(set(seen.values()))==10,'ambiguous templates')
    save(out/'catalog.json',seen)
    r['identity']=ctl;r['catalog']=seen
if __name__=='__main__':
    launch(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),OLD,preflight)
