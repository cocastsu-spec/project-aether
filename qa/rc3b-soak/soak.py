"""Bounded local qualification of the frozen broker. Never opens endpoints or signals PIDs."""
import argparse, hashlib, io, json, os, signal, sys, time
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
import psutil
from PIL import Image

HERE=Path(__file__).resolve().parent
ROOT=HERE/'snapshot'
SOURCE=ROOT/'rc3-broker'
sys.path.insert(0,str(SOURCE))
mono=time.monotonic
MIB=1024**2
ME=psutil.Process()
def check(ok, label):
    if not ok: raise AssertionError(label)
def sha(b): return hashlib.sha256(b).hexdigest()
def verify():
    pins={}
    for manifest,parent in [(HERE/'pins.sha256',ROOT),(SOURCE/'SOURCE.sha256',SOURCE)]:
        for line in manifest.read_text().splitlines():
            digest,path=line.split()
            file=parent/path
            check(sha(file.read_bytes())==digest,'source drift: '+path)
            pins[str(file.relative_to(ROOT))]=digest
    return pins
def utc():return datetime.now(timezone.utc).isoformat(timespec='milliseconds')
def emit(kind,**fields):
    row=dict(kind=kind,utc=utc(),seconds=round(mono()-started,4),**fields)
    with (out/'events.jsonl').open('a') as f:
        f.write(json.dumps(row,sort_keys=True)+'\n')
        f.flush()
    if kind!='round' or fields['number']%6==0:
        print(kind,row['utc'],row['seconds'],fields.get('number',''),flush=True)
def store(name,record):
    (out/name).write_text(json.dumps(record,sort_keys=True,indent=2)+'\n')
def measure():
    pids=[]; rss=0
    for p in ME.children(recursive=True):
        ident=(p.pid,p.create_time())
        pids.append(p.pid)
        rss+=p.memory_info().rss
        cpu=p.cpu_times()
        cpu_by_child[ident]=cpu.user+cpu.system
    here=ME.memory_info().rss/MIB
    t=ME.cpu_times()
    r=dict(descendant_pids=sorted(pids),descendant_rss_mib=round(rss/MIB,2),
       reviewer_rss_mib=round(here,2),descendant_cpu_sec=round(sum(cpu_by_child.values()),3),
       reviewer_cpu_sec=round(t.user+t.system,3),free_mib=psutil.virtual_memory().available//MIB,
       disk_free_mib=psutil.disk_usage(out).free//MIB,cpu_busy_pct=psutil.cpu_percent(interval=.12))
    check(r['free_mib']>768 and r['disk_free_mib']>512 and rss/MIB+here<512 and len(pids)<=12,'resource pressure')
    if r['cpu_busy_pct']>96: check(psutil.cpu_percent(interval=.35)<96,'host CPU pressure')
    samples.append(r)
    return r
def remaining(identities):
    still=[]
    for pid,born in identities:
        try:
            if psutil.Process(pid).create_time()==born:still.append(pid)
        except psutil.NoSuchProcess:pass
    return sorted(still)
def reserve(n):
    s=b.status()
    check(s['active_entries']==n and bool(any(s['reserved'].values()))==bool(n),'reservations')
    check(s['reserved']['mib']==84*n and s['reserved']['mcpu']==48*n,'unexpected ready cost')
    return s['reserved']
def call(client,what,**kw):
    data,raw=client.submit(what,**kw).result(timeout=6)
    check('error' not in data,str((what,data.get('error'))))
    if 'op_id' in kw:
        check(data['receipt']['state']=='OBSERVED' and data['receipt']['op_id']==kw['op_id'],'operation not observed')
    return data,raw
def no(client,what,want,**kw):
    d,_=client.submit(what,**kw).result(timeout=6)
    check(d.get('error')==want,'negative '+what+': '+str(d.get('error')))
    emit('negative',action=what,reason=want,receipt=d.get('receipt'))
    negatives.append(want)
    return d
def picture(tag,label,slider):
    d,raw=call(panel,'capture',**refs[tag])
    check(d['box_id']==refs[tag]['box_id'] and d['generation']==1 and d['task']==tasks[tag],'capture reference')
    check(d['sha256']==sha(raw) and d['sha256'] not in images,'stale/duplicate PNG')
    images.add(d['sha256'])
    file=tag+'-'+label+'.png'
    with Image.open(io.BytesIO(raw)) as image:
        check(image.format=='PNG' and image.size==(1024,640),'image spec')
        rgb=image.convert('RGB')
        identity=sha(rgb.crop((44,91,980,200)).tobytes())
        check(identity==headers.setdefault(tag,identity) and len(set(headers.values()))==len(headers),'wrong task/ID pixels')
        # Green slider fill/handle against a grey track. Infer the right edge from pixels.
        row=[x for x in range(46,978) if (lambda c:c[1]-c[0]>35 and c[0]<70)(rgb.getpixel((x,467)))]
        edge=max(row) if row else 0
        check(abs(edge-(65+round(9.12*slider)))<=6,'slider pixel disagreement: '+str((edge,slider)))
        saved=sha(rgb.crop((45,520,975,593)).tobytes())
        check(saved!=last_status.get(tag),'save status pixels not updated')
        last_status[tag]=saved
    (out/'shots'/file).write_bytes(raw)
    return dict(file=file,sha256=sha(raw),identity=identity,status=saved,slider_edge=edge)
def turn(i,live):
    label='%02d'%i
    target={'A':(18 if i%2 else 32),'B':(82 if i%2 else 68)}
    if live=='B':target['B']=92
    jobs={tag:agent.submit('drag',**refs[tag],duration_ms=240,value=target[tag],op_id='d'+tag+label) for tag in live}
    record={}
    for tag in live:
        d,_=jobs[tag].result(timeout=5)
        check(d.get('slider')==target[tag],'slider: '+str((d.get('slider'),d.get('error'))))
        receipt=d['receipt']
        ev=[e for e in d['events'] if e['widget']=='slider' and receipt['started_ns']<=e['time_ns']<=receipt['finished_ns']]
        check(ev[0]['kind']=='press' and ev[-1]['kind']=='release' and sum(e['kind']=='move' for e in ev)>=4,'drag not observed')
        record[tag]=dict(drag=receipt,drag_events=ev,target=target[tag])
    a=max(r['drag_events'][0]['time_ns'] for r in record.values())
    z=min(r['drag_events'][-1]['time_ns'] for r in record.values())
    if len(live)==2:
        check(z-a>100_000_000 and all(any(a<e['time_ns']<z and e['kind']=='move' for e in r['drag_events']) for r in record.values()),'overlap')
        overlaps.append(round((z-a)/1e6,3))
    for tag in live:
        ref=refs[tag]
        text=tag.lower()+label
        edit,_=call(panel,'append',**ref,op_id='e'+tag+label,text=text)
        typed[tag]+=text
        key=[e for e in edit['events'] if e['time_ns']>=edit['receipt']['started_ns'] and e['widget']=='entry' and e['kind']=='key']
        check(len(key)==len(text)+1,'expected End plus 3 key events')
        args=dict(**ref,op_id='s'+tag+label,target='button')
        saved,_=call(agent,'click',**args)
        observed,_=call(panel,'observe',**ref)
        foreign={'A':'b','B':'a'}[tag]
        actual=[edit['text'],saved['text'],observed['text']]
        checks=dict(text_order=all(v==typed[tag] for v in actual),
                    no_foreign_marker=all(foreign not in v for v in actual),
                    click_count=saved['save_clicks']==observed['save_clicks']==i,
                    dirty_after_edit=edit.get('dirty') is True and edit.get('saved_revision')==i-1,
                    clean_after_save=saved.get('dirty') is False and observed.get('dirty') is False,
                    revision=saved.get('saved_revision')==observed.get('saved_revision')==i,
                    entry_status=(edit.get('status_text') or '').startswith('Unsaved'),
                    save_status=(observed.get('status_text') or '').startswith('Saved'))
        if not all(checks.values()):
            emit('state_mismatch',tag=tag,round=i,checks=checks,expected=typed[tag],actual=actual)
            raise AssertionError('failed checks: '+str([k for k,v in checks.items() if not v]))
        check(observed['last_receipt']==saved['receipt'] and saved['slider']==target[tag],'receipt or slider')
        file=path[tag]/'home'/'work-note.txt'
        check(file.read_text()==typed[tag]+'\n' and file.stat().st_mode&0o777==0o600,'wrong note file')
        if i==1:
            check(no(panel,'click','already_recorded',**args)['receipt']==saved['receipt'],'wrong duplicate')
            no(agent,'click','op_id_conflict',**{**args,'target':'entry'})
        record[tag].update(checks=checks,status_before=edit['status_text'],status_after=observed['status_text'],edit=edit['receipt'],key_events=key,save=saved['receipt'],file_sha256=sha(file.read_bytes()),
           picture=picture(tag,label,observed['slider']),save_count=i)
    r=measure()
    check(sorted(r['descendant_pids'])==sorted(p for t in live for p,_ in descendants[t]),'child identity changed')
    emit('round',number=i,boxes=record,overlap_ms=overlaps[-1] if live=='AB' else None,resources=r,reserved=reserve(len(live)))
def alarm(*_):raise TimeoutError('bounded run: teardown deadline')
def run():
    global b,panel,agent
    pins=verify()
    from broker import Broker
    store('provenance.json',dict(source=pins,reviewer_sha256=sha(Path(__file__).read_bytes()),utc=utc(),python=sys.version))
    emit('baseline',resources=measure())
    b=Broker(work)
    panel,agent=b.pair()
    other,different=b.pair()
    for tag in 'AB':
        d,_=call(agent,'provision',task=tasks[tag],op_id='start'+tag)
        ref=refs[tag]={key:d[key] for key in ('box_id','generation')}
        path[tag]=work/ref['box_id']
        check(path[tag].is_dir() and ref['generation']==1,'profile')
        measure()
        descendants[tag]=set(cpu_by_child)-set().union(*descendants.values())
        check(len(descendants[tag])>=2,'wrapper and app not observed')
        emit('provision',tag=tag,reference=ref,reserved=reserve(len(refs)),processes=sorted(descendants[tag]),receipt=d['receipt'])
        no(different,'capture','unknown_box',**ref)
        no(other,'receipt','unknown_receipt',op_id='start'+tag)
        no(panel,'destroy','permission_denied',op_id='deny'+tag,**ref)
        no(agent,'click','stale_generation',box_id=ref['box_id'],generation=0,target='button',op_id='stale'+tag)
        no(agent,'destroy','stale_generation',box_id=ref['box_id'],generation=0,op_id='staled'+tag)
    begin=mono()
    emit('paired',host_policy=b.host,broker=b.id)
    for i in range(1,args.rounds+1):
        time.sleep(max(0,begin+10*(i-1)-mono()))
        turn(i,'AB')
    paired=mono()-begin
    emit('paired_complete',duration=paired)
    # One local, deliberate acknowledgement loss after a real click. No signal or process crash.
    app=b._actors[refs['A']['box_id']].app
    original=app.click
    clicks=[]
    def lost(*aa,**kw):
        original(*aa,**kw)
        clicks.append(mono())
        raise TimeoutError('owned synthetic lost acknowledgement')
    doomed=dict(**refs['A'],op_id='lost',target='button')
    with patch.object(app,'click',lost):
        r=no(agent,'click','outcome_unknown',**doomed)
        check(r['quarantined'] and r['receipt']['state']=='UNKNOWN','not quarantined')
        check(no(panel,'click','already_recorded',**doomed)['receipt']==r['receipt'],'lost receipt')
        no(agent,'click','quarantined',**{**doomed,'op_id':'fresh'})
        no(panel,'capture','quarantined',**refs['A'])
        check(len(clicks)==1,'silent retry')
    emit('ack_loss_control',original_click_returns=len(clicks),simulated=True)
    check(call(agent,'observe',**refs['B'])[0]['save_clicks']==args.rounds,'peer lost')
    for tag in 'AB':
        d,_=call(agent,'destroy',op_id='destroy'+tag,**refs[tag])
        no(agent,'capture','unknown_box',**refs[tag])
        check(d['state']=='destroyed' and not path[tag].exists() and not remaining(descendants[tag]),'cleanup failed')
        emit('destroy',tag=tag,receipt=d['receipt'],reserved=reserve(int(tag=='A')),missing_profile=True,unreaped=[])
        if tag=='A':turn(args.rounds+1,'B')
    check(not call(agent,'list')[0]['boxes'],'actor leaked')
    check(verify()==pins,'code changed during test')
    return paired
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--rounds',type=int,choices=range(2,61),default=60)
    args=ap.parse_args()
    out=args.out.resolve()
    out.mkdir(mode=0o700,exist_ok=False)
    (out/'shots').mkdir()
    work=out/'live'
    b=None
    tasks={'A':'Apricot | A','B':'Bluebell | B'}
    refs={};path={};descendants={};cpu_by_child={};typed={'A':'','B':''}
    samples=[];negatives=[];overlaps=[];images=set();headers={};last_status={}
    started=mono()
    signal.signal(signal.SIGALRM,alarm)
    signal.alarm(596)
    ok=False
    paired=0
    try:
        paired=run()
        ok=True
    except BaseException as ex:
        emit('failure',error=str(ex),type=type(ex).__name__)
        raise
    finally:
        signal.alarm(0)
        closing=b.close() if b else None
        left=remaining(cpu_by_child)
        elapsed=mono()-started
        clean=not left and not work.exists() and not ME.children(recursive=True) and not (closing or {}).get('cleanup_pending')
        emit('cleanup',report=closing,leftover=left,profile_root_exists=work.exists(),clean=clean)
        result=dict(status='PASS_QT_BROKER_ONLY' if ok and clean and elapsed<=600 else 'FAIL',planned_rounds=args.rounds,elapsed_seconds=round(elapsed,3),
          paired_completed_seconds=round(paired,3),paired_overlaps_ms=overlaps,unique_images=len(images),negatives=negatives,
          descendant_identities=len(cpu_by_child),clean=clean,peak_sampled_descendant_rss_mib=max((r['descendant_rss_mib'] for r in samples),default=None),
          sampled_descendant_cpu_seconds=round(sum(cpu_by_child.values()),3),samples=len(samples),utc=utc())
        store('result.json',result)
        print(json.dumps(result),flush=True)
        if ok:check(result['status'].startswith('PASS'),'teardown or deadline')
