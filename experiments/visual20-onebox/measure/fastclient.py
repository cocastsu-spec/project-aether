"""Timed independent clients. No production edits, no controller call shortcuts."""
import os,sys,time,json,io,base64,math,statistics,tempfile,subprocess,select,traceback,zlib
from pathlib import Path
from datetime import datetime,timezone
HOME=Path(__file__).resolve().parent
sys.path.insert(0,str(HOME))
sys.path.insert(0,str(HOME.parents[1]))
from oracle import *
now=time.monotonic_ns
def dump(path,row):path.write_text(json.dumps(row,ensure_ascii=True,indent=2)+'\n')
def emit(f,row):
    f.write(json.dumps(row,separators=(',',':'))+'\n');f.flush()
def pin(root):
    for line in (root/'SOURCE.sha256').read_text().splitlines():
        h,f=line.split(None,1);ok(sha((root/f).read_bytes())==h,'pin '+f)
    return sha((root/'SOURCE.sha256').read_bytes())
def stats(rows):
    a=sorted(rows);n=len(a)
    return dict(n=n,p50=a[math.ceil(n*.5)-1],p95=a[math.ceil(n*.95)-1],p99=a[math.ceil(n*.99)-1],max=max(a),over10=sum(x>10 for x in a),over20=sum(x>20 for x in a))
def callbacks(d):
    r=d['receipt']
    return [x for x in d['events'] if r['started_ns']<=x['time_ns']<=r['finished_ns']]
def check_events(op,events,args):
    if op=='click':
        ok([(x['kind'],x['widget']) for x in events]==[('press',args['target']),('release',args['target'])],'click event')
    elif op=='type':
        ok([(x['kind'],x['widget'],x['text']) for x in events]==[('key','entry',''),('key','entry',args['text'])],'wrong printable')
    else:
        ok(len(events)==10 and [x['kind'] for x in events]==['press']+8*['move']+['release'],'drag sequence')
        ok(all(x['widget']=='slider' and x['buttons']==1 for x in events[:-1]) and events[-1]['buttons']==0,'unheld drag')
        xs=[x['x'] for x in events]
        ok(xs[-2]==xs[-1]==10+round(args['value']*912/100) and len(set(xs))==9 and abs(xs[1]-xs[0])>=20,'bad path')
        ok(events[-1]['time_ns']-events[0]['time_ns']>=120000000,'shortened drag')
def state(d):
    return {k:d[k] for k in ('text','slider','save_clicks','saved_revision','dirty','status_text','sample')}
def check_state(st,text,slider,saves,saved):
    ok((st['text'],st['slider'],st['save_clicks'],st['saved_revision'],st['dirty'])==(text,slider,saves,saves,text!=saved),'bad postcondition')
def client(src,job_fd,report_fd,folder,mode):
    sys.path.insert(0,src)
    from seat import Client
    out=os.fdopen(int(report_fd),'w');job=os.fdopen(int(job_fd),'r')
    cat=load(HOME/'golden')
    class Timed(Client):
        def write(self,method,params,notification=False):
            p=dict(jsonrpc='2.0',method=method,params=params)
            if not notification:
                self.seq+=1;p['id']=self.seq
            data=(json.dumps(p,separators=(',',':'))+'\n').encode()
            self.tx=now()
            size=os.write(1,data)
            self.sent=now()
            ok(size==len(data),'short write')
            return self.seq
        def read(self,expected,invalid=False):
            b=sys.stdin.buffer.readline(2<<20);self.rx=now();self.nread=len(b)
            ok(b.endswith(b'\n'),'eof')
            d=json.loads(b)
            ok(d['id']==expected and d['jsonrpc']=='2.0' and 'result' in d,'wrong reply')
            return d['result']
        def image(self,value):
            d=json.loads(value['content'][0]['text']); img=value['content'][1]
            ok(img['mimeType']=='image/png' and img['type']=='image','no PNG')
            b=base64.b64decode(img['data'],validate=True);ok(sha(b)==d['sha256'],'png hash')
            from fastpng import FullRGB; im=FullRGB(b)
            ok(im.size==(1024,640),'size')
            return d,b,im
    c=Timed()
    c.call('initialize',protocolVersion='2025-11-25',capabilities={},clientInfo={'name':'visual-test','version':'1'})
    c.write('notifications/initialized',{},True)
    c.caps=c.tool('capabilities');g=c.caps['grant'];s=g['seat'];broker=c.caps['broker_id']
    c.ref={k:g[k] for k in ('box_id','generation')}
    begin=now();meta,b,im=c.tool('capture',**c.ref)
    tag=sha(im.crop((21,80,975,206)).tobytes())
    cold=dict(t0=begin,tx=c.tx,rx=c.rx,verified=now(),identity=tag,sha256=sha(b),bytes=len(b))
    (Path(folder)/f'{s}-cold.png').write_bytes(b)
    c.do('click','focus',target='entry')
    text='seat-'+s+'-'
    d=c.do('type','seed',text=text)
    last=d['receipt']['sequence'];slider=0;saves=0;saved=None
    ok(d['text']==text and d['slider']==slider and d['save_clicks']==saves,'seed')
    emit(out,dict(seat=s,grant=g,broker=broker,pid=os.getpid(),cold=cold))
    for line in job:
        task=json.loads(line)
        if task['op']=='quit':break
        if task['op']=='prepare':
            if task['role']=='type':last=c.do('click','prepare-'+str(task['i']),target='entry')['receipt']['sequence']
            emit(out,{'ok':True})
            continue
        delta=(task['release']-now())/1e9
        if delta>0:time.sleep(delta)
        # Preparation of command and expected visible outcome is on the clock.
        t0=now();op=task['op'];i=task['i'];oid=f'op-{s}-{i}';payload=task['payload']
        before={'click':saves,'type':text,'drag':slider}[op]
        if op=='click':saves+=1;saved=text
        elif op=='type':text+=payload['text']
        elif op=='drag':slider=payload['value']
        token=op+':'+str({'click':saves,'type':text,'drag':slider}[op])
        expected=dict(**c.ref,broker_id=broker,op_id=oid,action=op,token=token,previous_token=op+':'+str(before),after_sequence=last,saved_revision=saves)
        d=c.do(op,oid,**payload,**({'visual':True} if mode=='roi' else {}))
        tx,sent,rx,wire=c.tx,c.sent,c.rx,c.nread
        r=d['receipt'];events=callbacks(d);st=state(d)
        check_events(op,events,payload)
        check_state(st,text,slider,saves,saved)
        expected.update(tx_ns=tx,event_ns=events[-1]['time_ns'],sample=st['sample'])
        times=dict(t0=t0,tx=tx,sent=sent,rx=rx)
        def issue(seen,next_payload):
            ok(seen==token,'wrong next')
            times['verified_ready']=now()
            nxt=c.do('click',f'next-{s}-{i}',**next_payload)
            times.update(next_tx=c.tx,next_sent=c.sent,next_rx=c.rx)
            return nxt,next_payload
        if mode=='roi':
            visual=d['visual'];times['frame_rx']=rx;times['rendered']=visual['rendered_ns']
            follow,target=act_if_verified(visual,r,expected,cat,issue)
            raw=json.dumps(visual,separators=(',',':')).encode()
            suffix='json';meta_frame=None
        else:
            receipt_check(r,expected)
            meta_frame,raw,im=c.tool('capture',**c.ref)
            times.update(capture_tx=c.tx,frame_rx=c.rx);wire+=c.nread
            ok(meta_frame['last_receipt']==r and tag==sha(im.crop((21,80,975,206)).tobytes()),'wrong PNG or action')
            seen=pixels(im,(0,0),expected,cat)
            follow,target=issue(seen,decide(seen))
            suffix='png'
        # No disk write, no additional capture or controller gate before actual next action.
        nr=follow['receipt'];ne=callbacks(follow);ns=state(follow)
        check_events('click',ne,target)
        ok(nr['sequence']>r['sequence'] and nr['box_id']==g['box_id'] and nr['op_id']==f'next-{s}-{i}' and nr['generation']==g['generation'],'next receipt')
        if target['target']=='button':saves+=1;saved=text
        check_state(ns,text,slider,saves,saved)
        last=nr['sequence']
        fname=f'{s}-{i}.'+suffix
        (Path(folder)/fname).write_bytes(raw)
        emit(out,dict(s=s,a=task,expected=expected,t=times,receipt=r,events=events,state=st,next_command=target,
                      next_receipt=nr,next_state=ns,next_events=ne,frame=dict(file=fname,sha256=sha(raw),meta=meta_frame),wire_bytes=wire))
def child_read(ch):
    ok(select.select([ch[2]],[],[],9)[0],'child timeout')
    return json.loads(ch[2].readline())
def trial(src,out,mode,n,off):
    warm=6;start=now()
    out.mkdir(parents=True,exist_ok=False)
    (out/'frames').mkdir()
    summary=dict(utc=datetime.now(timezone.utc).isoformat(),source=pin(src),mode=mode,offset_ms=off,n=n,warmup_count=warm,status='PENDING',initial={},provision_ms={},clock=str(time.get_clock_info('monotonic')),
        scripts={x:sha((HOME/x).read_bytes()) for x in ('loop.py','oracle.py','golden/catalog.json')})
    dump(out/'summary.json',summary)
    sys.path.insert(0,str(src))
    from authority import Authority,SLOTS
    children={};records=[];expected={};epochs=[]
    report=(out/'events.jsonl').open('x')
    with tempfile.TemporaryDirectory(dir=out,prefix='profiles-') as tmp:
        auth=Authority(Path(tmp)/'fleet')
        try:
            for s in SLOTS:
                jr,jw=os.pipe();rr,rw=os.pipe();begin=now();e=auth.issue(s)
                summary['provision_ms'][s]=(now()-begin)/1e6
                try:
                    p=subprocess.Popen([sys.executable,'-I','-B',str(Path(__file__).resolve()),'child',str(src),str(jr),str(rw),str(out/'frames'),mode],stdin=e.stdin,stdout=e.stdout,pass_fds=(jr,rw),env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'})
                finally:os.close(jr);os.close(rw);e.close()
                children[s]=(p,os.fdopen(jw,'w'),os.fdopen(rr))
            for s,ch in children.items():
                g=child_read(ch)
                ok(g['seat']==s and g['pid']==ch[0].pid and g['broker']==auth.broker.id,'client')
                summary['initial'][s]=g
                expected[s]=dict(box=g['grant']['box_id'],text='seat-'+s+'-',slider=0,saves=0,saved=None)
            ok(len({x['box'] for x in expected.values()})==len({x['cold']['identity'] for x in summary['initial'].values()})==3,'scope collision')
            ok(auth.broker.status()['active_entries']==3,'not 3')
            for i in range(warm+n):
                batch={}
                for j,(s,ch) in enumerate(children.items()):
                    role=('click','type','drag')[(i+j)%3];d=expected[s]
                    payload={'click':{'target':'button'},'type':{'text':chr(97+(7*i+3*j)%26)},'drag':{'duration_ms':120,'value':87 if d['slider']<50 else 12}}[role]
                    batch[s]=dict(i=i,op=role,payload=payload)
                    emit(ch[1],dict(op='prepare',i=i,role=role))
                for ch in children.values():ok(child_read(ch)['ok'],'prepare')
                release=now()+8_000_000
                for s,ch in children.items():
                    a=batch[s];a['release']=release+(0 if a['op']=='drag' else off*1000000)
                    emit(ch[1],a)
                group={}
                for s,ch in children.items():
                    row=child_read(ch);a=batch[s];d=expected[s];role=a['op'];t=row['t'];r=row['receipt'];nr=row['next_receipt']
                    ok(a==row['a'] and s==row['s'] and r['box_id']==nr['box_id']==d['box'],'misroute')
                    if role=='click':d['saves']+=1;d['saved']=d['text']
                    if role=='type':d['text']+=a['payload']['text']
                    if role=='drag':d['slider']=a['payload']['value']
                    check_state(row['state'],d['text'],d['slider'],d['saves'],d['saved'])
                    ok(row['next_command']=={'target':'button' if role=='type' else 'entry'},'next action')
                    if role=='type':d['saves']+=1;d['saved']=d['text']
                    check_state(row['next_state'],d['text'],d['slider'],d['saves'],d['saved'])
                    note=auth.broker.root/d['box']/'home/work-note.txt'
                    ok(not note.exists() if d['saved'] is None else note.read_bytes()==(d['saved']+'\n').encode(),'bad bytes')
                    row['note_sha256']=sha(note.read_bytes()) if note.exists() else None
                    ok(t['t0']<=t['tx']<=r['accepted_ns']<=r['started_ns']<=row['events'][-1]['time_ns']<=r['finished_ns']<=t['rx']<=t['frame_rx']<=t['verified_ready']<=t['next_tx']<=t['next_sent']<=t['next_rx'],'wrong clock')
                    ok(t['next_tx']<=nr['accepted_ns']<=nr['started_ns']<=row['next_events'][0]['time_ns']<=nr['finished_ns']<=t['next_rx'],'wrong next clock')
                    metrics={k:(t[k]-t['t0'])/1e6 for k in ('rx','frame_rx','verified_ready','next_tx','next_sent','next_rx')}
                    metrics.update(write_to_verified=(t['verified_ready']-t['tx'])/1e6,write_to_next_sent=(t['next_sent']-t['tx'])/1e6,
                                   client_decode_and_check=(t['verified_ready']-t['frame_rx'])/1e6,next_app=(row['next_events'][0]['time_ns']-t['t0'])/1e6,
                                   last_event_to_verified=(t['verified_ready']-row['events'][-1]['time_ns'])/1e6)
                    if mode=='roi':metrics.update(render=(t['rendered']-t['t0'])/1e6)
                    row.update(metrics=metrics,phase='warmup' if i<warm else 'sample')
                    emit(report,row);group[role]=row;records.append(row)
                dr=group['drag']['events']
                others=('click','type')
                epoch=dict(i=i,peers_in_hold=all(dr[0]['time_ns']<group[k]['events'][-1]['time_ns']<dr[-1]['time_ns'] for k in others),
                           both_next_sent_in_hold=all(dr[0]['time_ns']<group[k]['t']['next_sent']<dr[-1]['time_ns'] for k in others),
                           common= max(x['t']['tx'] for x in group.values())<min(x['t']['next_sent'] for x in group.values()),
                           send_skew=(max(x['t']['tx'] for x in group.values())-min(x['t']['tx'] for x in group.values()))/1e6,
                           hold_ms=(dr[-1]['time_ns']-dr[0]['time_ns'])/1e6)
                with (out/'epochs.jsonl').open('a') as f:emit(f,epoch)
                if i>=warm:epochs.append(epoch)
                if (i+1)%10==0:print('completed',i+1,flush=True)
            summary['rows']=len(records)
            ok(summary['rows']==3*(n+warm),'missing')
            for stage in ('sample','warmup'):
                summary[stage]={}
                for role in ('click','type','drag'):
                    q=[z['metrics'] for z in records if z['phase']==stage and z['a']['op']==role]
                    summary[stage][role]={k:stats([x[k] for x in q]) for k in q[0]}
            summary['epochs']={k:sum(x[k] for x in epochs) for k in ('peers_in_hold','both_next_sent_in_hold','common')}
            summary['epochs'].update({k:stats([x[k] for x in epochs]) for k in ('send_skew','hold_ms')})
            summary['status']='MEASURED_QT_VISUAL_ONLY'
        except BaseException:
            summary.update(error=traceback.format_exc(),status='INVALID')
            raise
        finally:
            report.close()
            for p,w,r in children.values():
                try:emit(w,{'op':'quit'})
                except Exception:pass
                w.close();r.close()
            for p,w,r in children.values():
                try:p.wait(5)
                except subprocess.TimeoutExpired:p.terminate();p.wait(3)
            try:
                summary['cleanup']=auth.close();summary['exit']=[p.returncode for p,w,r in children.values()]
                ok(not any(summary['exit']) and pin(src)==summary['source'] and not summary['cleanup']['profiles'] and not summary['cleanup']['ledger']['active_entries'],'cleanup')
            except BaseException:
                summary['status']='INVALID';summary['cleanup_error']=traceback.format_exc();raise
            finally:
                summary['elapsed']=(now()-start)/1e9
                dump(out/'summary.json',summary)
if __name__=='__main__':
    if sys.argv[1]=='child':client(*sys.argv[2:])
    else:trial(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3],int(sys.argv[4]),int(sys.argv[5]))
