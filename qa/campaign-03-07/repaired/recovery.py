"""Controlled self-exit via existing opt-in test fixture. No external targets or signals."""
import sys,os,time,json,psutil,secrets,shutil,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from install import check,save,sha,verify,provenance
now=time.monotonic_ns
S='ABC'
def run(root,d):
    verify(root);sys.path.insert(0,str(root/'rc3-broker'))
    from broker import Broker
    d.mkdir(exist_ok=False,mode=0o700)
    b=Broker(d/'fleet',test_worker_exit=True)
    from transport import Pipe
    clients={t:Pipe(b.pair()[1],t,d) for t in S}
    calls=[];children={};refs={};report=dict(provenance=provenance(),issuer=b.id,inventory=[],initial={},steps={},denied=[],snapshots={})
    markers={t:t+'-'+secrets.token_hex(5) for t in S}
    report['markers']=markers
    def observe_children():
        for q in psutil.Process().children(recursive=True):
            children[q.pid]=q.create_time()
    def submit(t,name,ref=None,**args):
        if name not in ('provision','capabilities','list','receipt'):args={**(refs[t] if ref is None else ref),**args}
        call=dict(seat=t,op=name,args=args,start_ns=now())
        calls.append(call)
        future=clients[t].submit(name,**args)
        def collect(expected=None,filename=None):
            data,raw=future.result(timeout=10);call.update(finish_ns=now(),data=data)
            check(data.get('error')==expected,'expected '+str(expected)+' for '+str(name)+' on '+t+'; got '+str(data.get('error')))
            if filename:
                check(raw and raw.startswith(b'\x89PNG') and sha(raw)==data['sha256'],'wrong frame')
                (d/filename).write_bytes(raw);call['file']=filename
            if 'receipt' in data and expected is None and name!='receipt':
                check(data['receipt']['state']=='OBSERVED','receipt failed')
            return data
        return collect
    def direct(t,name,**kw):return submit(t,name,**kw)()
    def same(t,step,value):
        data=direct(t,'observe')
        check(data['text']==value and data['box_id']==refs[t]['box_id'],'wrong box text')
        savefile=d/(step+'-'+t+'.txt');note=home(t)/'work-note.txt'
        check(note.read_bytes()==(value+'\n').encode(),'wrong crossed bytes')
        shutil.copyfile(note,savefile)
        frame=submit(t,'capture')(filename=step+'-'+t+'.png')
        check(frame['box_id']==refs[t]['box_id'],'crossed frame')
    def home(t):return b.root/refs[t]['box_id']/'home'
    def spawn(t,name):
        dat=direct(t,'provision',task='QA '+name,op_id='provision-'+name)
        refs[t]={k:dat[k] for k in ('box_id','generation')}
        ready=direct(t,'observe')
        check(ready['state']=='running' and not ready['text'] and not ready['saved_revision'] and not ready['slider'] and not (home(t)/'work-note.txt').exists(),'not empty')
        ident=json.loads((home(t)/'.worker').read_text())
        report['initial'][name]=dict(ref=refs[t].copy(),worker=ident,at_ns=now())
        submit(t,'capture')(filename=name+'-empty.png')
        observe_children()
    def input_note(t,label,txt,save_it=True):
        direct(t,'click',target='entry',op_id=label+'-focus')
        direct(t,'type',text=txt,op_id=label+'-type')
        if save_it:direct(t,'click',target='button',op_id=label+'-save')
    def inventory(stage,count):
        s=b.status();report['inventory'].append(dict(stage=stage,ns=now(),entries=s['active_entries'],reserved=s['reserved'],cleanup_pending=s['cleanup_pending']))
        check(s['active_entries']==count and s['reserved']['surfaces']==count and s['cleanup_pending']==0,'ledger')
    def destroy(t,label):
        p=home(t).parent;v=direct(t,'destroy',op_id='destroy-'+label)
        check(not p.exists() and v['state']=='destroyed','destroy')
    def cross(stage):
        for t in S:
            for u in S:
                if t==u:continue
                for tool,args in [('capture',{}),('observe',{}),('click',dict(target='button',op_id=stage+'-foreign-click-'+u)),('type',dict(text='wrong-'+u,op_id=stage+'-foreign-type-'+u))]:
                    submit(t,tool,ref=refs[u],**args)('unknown_box')
                report['denied'].append(dict(stage=stage,pair=t+'→'+u,count=4))
    try:
        for t in S:spawn(t,t)
        inventory('initial',3)
        for t in S:input_note(t,t,markers[t])
        cross('before')
        for t in S:same(t,'baseline',markers[t])
        old=refs['A'].copy()
        input_note('A','commit',' - lost acknowledgement',save_it=False)
        submit('A','capture')(filename='before-crash-A.png')
        # Test-only access is restricted to the pre-existing sanctioned self-exit instrument.
        leader=b._actors[old['box_id']].app._child
        report['armed_ns']=now()
        (home('A')/'.arm').touch(exist_ok=False)
        pending={t:submit(t,'drag',value=v,duration_ms=1100,op_id='survive-'+t) for t,v in [('B',42),('C',73)]}
        time.sleep(.17)
        crash=submit('A','click',target='button',op_id='crash-once')('outcome_unknown')
        exitcode=leader.wait(timeout=5);confirmed=now()
        report.update(exit_code=exitcode,confirmed_ns=confirmed,exiting=json.loads((home('A')/'.exit').read_text()))
        check(exitcode==73 and crash['receipt']['state']=='UNKNOWN' and crash['quarantined'],'lost ACK')
        check(direct('A','receipt',op_id='crash-once')['receipt']==crash['receipt'],'retry')
        submit('A','type',text='blocked after unknown',op_id='must-not-mutate')('quarantined')
        submit('A','capture')('quarantined')
        report['after_error_listing']=direct('A','list')
        shutil.copyfile(home('A')/'work-note.txt',d/'uncertain-A.txt')
        check((d/'uncertain-A.txt').read_bytes()==(markers['A']+' - lost acknowledgement\n').encode(),'uncertain bytes')
        inventory('quarantined',3)
        holds={t:pending[t]() for t in 'BC'}
        for t,dn in holds.items():
            rec=dn['receipt'];ev=[e for e in dn['events'] if rec['started_ns']<=e['time_ns']<=rec['finished_ns']]
            check(ev[0]['kind']=='press' and ev[-1]['kind']=='release' and ev[0]['time_ns']<crash['receipt']['started_ns']<confirmed<ev[-1]['time_ns'],'not held')
        values={}
        for t in 'BC':
            fresh=secrets.token_hex(4)
            input_note(t,'after-exit-'+t,' '+fresh)
            values[t]=markers[t]+' '+fresh;same(t,'after-exit',values[t])
        report['before_retire_listing']=direct('A','list')
        destroy('A','A-old');inventory('retired-A',2)
        submit('A','capture',ref=old)('unknown_box')
        spawn('A','A2');inventory('fresh-A',3)
        check(old['box_id']!=refs['A']['box_id'],'old identity reused')
        submit('A','type',ref=old,text='stale',op_id='after-recycle-old-ref')('unknown_box')
        submit('A','type',ref=dict(box_id=refs['A']['box_id'],generation=0),text='stale',op_id='after-recycle-old-gen')('stale_generation')
        check(direct('A','receipt',op_id='crash-once')['receipt']==crash['receipt'],'quarantine receipt rewritten')
        cross('after')
        for t in S:
            suffix='new-'+secrets.token_hex(4)
            input_note(t,'fresh-'+t,suffix)
            values[t]=values.get(t,'')+suffix
            same(t,'fresh',values[t])
        report['final_text']=values;report['final_refs']=refs.copy()
        for i,t in enumerate('BAC'):destroy(t,t+'-last');inventory('destroy-'+t,2-i)
        verify(root)
        report['completed']=True
    finally:
        for channel in clients.values():channel.close()
        report['cleanup']=b.close()
        living=[]
        for pid,created in children.items():
            try:
                if psutil.Process(pid).create_time()==created:living.append(pid)
            except psutil.NoSuchProcess:pass
        report.update(left=living,tracked_count=len(children),root_gone=not b.root.exists())
        save(d/'report.json',report)
        (d/'calls.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in calls),encoding='utf8')
        check(not living and report['root_gone'] and not report['cleanup']['profiles'],'retirement')
if __name__=='__main__':run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
