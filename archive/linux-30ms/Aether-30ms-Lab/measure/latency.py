"""Three real local subscriber processes + the existing private Qt authority.
No edits to production code, no in-process short circuit of the MCP transport.
"""
import os,sys,subprocess,time,json,base64,hashlib,io,math,statistics,tempfile,traceback,select
from pathlib import Path
from datetime import datetime,timezone
from PIL import Image
now=time.monotonic_ns
def check(ok,err):
    if not ok:raise RuntimeError(err)
def digest(b):return hashlib.sha256(b).hexdigest()
def emit(f,d):
    f.write(json.dumps(d,separators=(',',':'))+'\n'); f.flush()
def dump(p,d):
    p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
def client(source,job_fd,report_fd,folder):
    out=os.fdopen(int(report_fd),'w')
    job=os.fdopen(int(job_fd),'r')
    sys.path.insert(0,source)
    from seat import Client
    class Timed(Client):
        def write(self,method,params,notification=False):
            d=dict(jsonrpc="2.0",method=method,params=params)
            if not notification:
                self.seq+=1
                d['id']=self.seq
            blob=(json.dumps(d,separators=(',',':'))+'\n').encode()
            if self.until_ns:
                delta=(self.until_ns-now())/1e9
                if delta>0: time.sleep(delta)
                self.until_ns=None
            self.tx=now()
            check(os.write(1,blob)==len(blob),'short write')
            return self.seq
        def read(self,expected,invalid=False):
            raw=sys.stdin.buffer.readline(2<<20)
            self.rx=now()
            check(raw.endswith(b'\n'),'stream EOF')
            value=json.loads(raw)
            check(value['id']==expected and value['jsonrpc']=='2.0' and 'result' in value,'rpc')
            return value['result']
    c=Timed()
    c.until_ns=None
    c.call('initialize',protocolVersion='2025-11-25',capabilities={},clientInfo={'name':'measure','version':'1'})
    c.write('notifications/initialized',{},True)
    c.caps=c.tool('capabilities')
    g=c.caps['grant']; s=g['seat']
    c.ref={k:g[k] for k in ('box_id','generation')}
    def action(name,op,**kw):return c.do(name,op,**kw)
    def snap(label):
        raw=c.tool('capture',**c.ref)
        t,rx=c.tx,c.rx
        png=base64.b64decode(raw,validate=True)
        im=Image.open(io.BytesIO(png));im.load()
        check(im.size==(1024,640),'frame dimensions')
        # Fixed identity and task region (not the mutable text or slider).
        tag=digest(im.crop((21,80,975,206)).tobytes())
        check(im.getbbox() is not None,'empty PNG')
        dr=Path(folder)/f'{s}-{label}.png'
        dr.write_bytes(png)
        return dict(file=dr.name,sha256=digest(png),tx=t,rx=rx,validated=now(),identity=tag)
    check(c.tool('observe',**c.ref)['text']=='','nonempty profile')
    action('click','seedfocus',target='entry')
    d=action('type','seedtype',text='seat-'+s+'-')
    emit(out,dict(seat=s,grant=g,pid=os.getpid(),broker=c.caps['broker_id'],init=snap('init'),text=d['text']))
    for line in job:
        a=json.loads(line)
        if a['op']=='quit':break
        if a['op']=='prepare':
            if a['role']=='type':action('click','focus-'+str(a['i']),target='entry')
            emit(out,{'ok':True})
            continue
        c.until_ns=a['release']
        d=action(a['op'],a['op_id'],**a['payload'])
        r=d['receipt']; tx,rx=c.tx,c.rx
        event=[e for e in d['events'] if r['started_ns']<=e['time_ns']<=r['finished_ns']]
        m={k:d[k] for k in ('text','slider','dirty','save_clicks','saved_revision','status_text','sample')}
        capture=snap(a['i'])
        obs=c.tool('observe',**c.ref)
        check(all(obs[k]==m[k] for k in ('text','slider','dirty','save_clicks','saved_revision')),'postframe state changed')
        emit(out,dict(s=s,a=a,tx=tx,rx=rx,events=event,capture=capture,receipt=r,state=m))
def pin(root):
    p=root/'SOURCE.sha256'
    for line in p.read_text().splitlines():
        h,name=line.strip().split(None,1)
        check(digest((root/name).read_bytes())==h,'Pin mismatch: '+name)
    return digest(p.read_bytes())
def stats(ms):
    ms=sorted(ms)
    q=lambda z:round(ms[math.ceil(len(ms)*z)-1],4)
    return dict(n=len(ms),p50=q(.5),p95=q(.95),p99=q(.99),max=q(1),sd=round(statistics.pstdev(ms),4),over30=sum(x>30 for x in ms))
def child_read(ch):
    check(select.select([ch[2]],[],[],12)[0],'child timeout')
    return json.loads(ch[2].readline())
def trial(root,out,n,duration=120,offset=10,warmup=6):
    start=now()
    out.mkdir(parents=True,exist_ok=False)
    (out/'frames').mkdir()
    summary={'source':pin(root),'test':digest(Path(__file__).read_bytes()),'utc':datetime.now(timezone.utc).isoformat(),'python':sys.version,'clock':str(time.get_clock_info('monotonic')),'warmup':warmup,'target_n':n,'duration_ms':duration,'offset_ms':offset,'status':'PENDING','initial':{},'provision_ms':{},'finished_epochs':0}
    dump(out/'summary.json',summary)
    sys.path.insert(0,str(root))
    from authority import Authority,SLOTS
    children={}; history=[]; records=[]; expected={}; ids=set()
    report=(out/'events.jsonl').open('x')
    with tempfile.TemporaryDirectory(dir=out,prefix='profiles-') as tmp:
        auth=Authority(Path(tmp)/'fleet')
        try:
            for s in SLOTS:
                jr,jw=os.pipe(); rr,rw=os.pipe()
                begin=now()
                e=auth.issue(s)
                summary['provision_ms'][s]=(now()-begin)/1e6
                try:
                    proc=subprocess.Popen([sys.executable,'-I','-B',str(Path(__file__).resolve()),'child',str(root),str(jr),str(rw),str(out/'frames')],stdin=e.stdin,stdout=e.stdout,pass_fds=(jr,rw),env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'})
                finally:
                    os.close(jr);os.close(rw);e.close()
                children[s]=(proc,os.fdopen(jw,'w'),os.fdopen(rr))
            for s,ch in children.items():
                g=child_read(ch)
                check(g['seat']==s and g['broker']==auth.broker.id and g['pid']==ch[0].pid,'wrong client or broker')
                check(g['text']=='seat-'+s+'-','wrong seed')
                summary['initial'][s]=g
                expected[s]=dict(text=g['text'],saved=None,slider=0,count=0,box=g['grant']['box_id'],tag=g['init']['identity'])
            check(len({v['tag'] for v in expected.values()})==len({v['box'] for v in expected.values()})==3,'identity collision')
            check(auth.broker.status()['active_entries']==3,'not three reservations')
            for i in range(n+warmup):
                batch={}
                for j,(s,ch) in enumerate(children.items()):
                    role=['click','type','drag'][(i+j)%3]
                    d=expected[s]
                    payload={'click':{'target':'button'},'type':{'text':chr(97+(7*i+3*j)%26)},'drag':{'duration_ms':duration,'value':87 if d['slider']<50 else 12}}[role]
                    batch[s]=dict(op=role,op_id=f'op-{s}-{i}',i=i,payload=payload)
                    emit(ch[1],dict(op='prepare',role=role,i=i))
                for ch in children.values():check(child_read(ch)['ok'],'preparation failed')
                release=now()+8_000_000
                for s,ch in children.items():
                    a=batch[s]
                    # Keep peer click and editor inside the held drag without hiding any service latency.
                    a['release']=release+(0 if a['op']=='drag' else offset*1_000_000)
                    emit(ch[1],a)
                phase='warmup' if i<warmup else 'sample'
                spread={}; group={}
                for s,ch in children.items():
                    rec=child_read(ch)
                    a=rec['a']; name=a['op']; payload=a['payload']; d=expected[s]
                    check(rec['s']==s and a==batch[s],'misrouted result')
                    t,rx=rec['tx'],rec['rx']; e=rec['events']; r=rec['receipt']; st=rec['state']; cap=rec['capture']
                    check(r['op_id'] not in ids and r['op_id']==a['op_id'] and r['box_id']==d['box'] and r['generation']==1,'duplicate/foreign receipt')
                    ids.add(r['op_id'])
                    check(cap['identity']==d['tag'],'foreign PNG')
                    check(all(x<=y for x,y in zip(st['sample'],st['sample'][1:])),'unbracketed monotonic app sample')
                    if name=='click':
                        check([(z['kind'],z['widget']) for z in e]==[('press','button'),('release','button')],'click callback missing')
                        target=e[0];d['count']+=1;d['saved']=d['text']
                    if name=='type':
                        actual=[z for z in e if z['kind'] in ('key','input') and z.get('text')]
                        check(len(actual)==1 and actual[0]['widget']=='entry' and actual[0]['text']==payload['text'],'printable callback missing')
                        target=actual[0];d['text']+=payload['text']
                    if name=='drag':
                        moves=[z for z in e if z['kind']=='move' and z['widget']=='slider' and z['buttons']&1 and z['x']!=e[0]['x']]
                        check(len({z['x'] for z in moves})>=2 and e[0]['kind']=='press' and e[-1]['kind']=='release','not an actual drag')
                        target=moves[0];d['slider']=payload['value']
                        check(e[-1]['time_ns']-e[0]['time_ns']>=(duration-3)*1e6,'drag duration shortened')
                    check(st['text']==d['text'] and st['slider']==d['slider'] and st['save_clicks']==st['saved_revision']==d['count'],'state differs')
                    check(st['dirty']==(d['saved']!=d['text']),'dirty flag')
                    note=auth.broker.root/d['box']/'home/work-note.txt'
                    check(not note.exists() if d['saved'] is None else note.read_bytes()==(d['saved']+'\n').encode(),'file changed')
                    tt=target['time_ns']
                    check(t<=r['accepted_ns']<=r['started_ns']<=e[0]['time_ns']<=tt<=e[-1]['time_ns']<=r['finished_ns']<=rx<=cap['tx']<=cap['rx']<=cap['validated'],'timing/clock invalid')
                    spread[name]=[e[0]['time_ns'],tt,e[-1]['time_ns']]
                    metrics=dict(event=(tt-t)/1e6,first_any=(e[0]['time_ns']-t)/1e6,accept=(r['accepted_ns']-t)/1e6,
                      queue=(r['started_ns']-r['accepted_ns'])/1e6,receipt=(rx-t)/1e6,server_done=(r['finished_ns']-t)/1e6,
                      png_after_action=(cap['rx']-t)/1e6,png_round_trip=(cap['rx']-cap['tx'])/1e6,
                      png_decoded=(cap['validated']-t)/1e6,client_lateness=(t-a['release'])/1e6)
                    rec.update(metrics=metrics,phase=phase)
                    group[name]=rec
                    emit(report,rec)
                d=spread['drag']
                span=lambda v:(max(v)-min(v))/1e6
                held=all(d[0]<spread[k][1]<d[-1] for k in ('click','type'))
                epoch=dict(i=i, both_peers_during_hold=held,send_skew=span([r['tx'] for r in group.values()]),
                    event_skew=span([z[1] for z in spread.values()]),first_any_skew=span([z[0] for z in spread.values()]),
                    lateness_skew=span([r['tx']-r['a']['release'] for r in group.values()]),
                    actual_hold=(d[-1]-d[0])/1e6,
                    true_concurrency=all(group[k]['tx']<group['drag']['rx'] and group[k]['rx']>group['drag']['tx'] for k in ('click','type')))
                if phase=='sample':history.append(epoch)
                with (out/'epochs.jsonl').open('a') as f: emit(f,epoch)
                if phase=='sample':records.extend(group.values())
                summary['finished_epochs']=i+1
                if (i+1)%10==0:
                    print('epoch',i+1,flush=True)
            for role in ('click','type','drag'):
                samples=[a['metrics'] for a in records if a['a']['op']==role]
                check(len(samples)==n,'sample loss')
                summary[role]={k:stats([m[k] for m in samples]) for k in samples[0]}
            summary['epochs']={k:stats([row[k] for row in history]) for k in ('send_skew','event_skew','first_any_skew','lateness_skew','actual_hold')}
            summary['epochs']['both_peers_during_hold']=sum(x['both_peers_during_hold'] for x in history)
            summary['epochs']['true_concurrency']=sum(x['true_concurrency'] for x in history)
            summary['observed_actions']=len(ids)
            summary['planned_actions']=3*(n+warmup)
            check(len(ids)==3*(n+warmup),'missing samples')
            summary['pass_30ms_per_action']={r:summary[r]['event']['p95']<=30 for r in ('click','type','drag')}
            summary['status']='MEASURED_QT_ONLY'
        except BaseException:
            summary['error']=traceback.format_exc()
            summary['status']='INVALID'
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
                summary['cleanup']=auth.close()
                summary['client_exit_codes']=[p.returncode for p,w,r in children.values()]
                check(all(x==0 for x in summary['client_exit_codes']),'unclean client EOF')
                check(pin(root)==summary['source'],'source drift')
            except BaseException:
                summary['cleanup_error']=traceback.format_exc();summary['status']='INVALID';raise
            finally:
                summary['elapsed_s']=(now()-start)/1e9
                dump(out/'summary.json',summary)
if __name__=='__main__':
    if sys.argv[1]=='child':client(*sys.argv[2:])
    else:trial(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),int(sys.argv[3]),int(sys.argv[4]) if len(sys.argv)>4 else 120,int(sys.argv[5]) if len(sys.argv)>5 else 10)
