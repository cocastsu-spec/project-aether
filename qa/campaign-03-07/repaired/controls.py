"""Benign controls: clean idle app close and real Save I/O failure without worker death."""
import sys,time,json,psutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from install import check,save,verify,provenance
from transport import Pipe
now=time.monotonic_ns
def run(root,d):
    verify(root);sys.path.insert(0,str(root/'rc3-broker'))
    from broker import Broker
    d.mkdir(exist_ok=False,mode=0o700)
    b=Broker(d/'fleet')
    c={t:Pipe(b.pair()[1],t,d) for t in 'ABC'}
    refs={};tracked={};log=[];report={'provenance':provenance(),'issuer':b.id,'samples':[]}
    def submit(t,op,**args):
        if op not in ('list','provision','receipt'):args.update(refs[t])
        q=dict(seat=t,op=op,args=args,sent_ns=now());log.append(q)
        f=c[t].submit(op,**args)
        def get(err=None):
            dat,_=f.result(timeout=6)
            q.update(received_ns=now(),data=dat)
            check(dat.get('error')==err,op+' '+str(dat.get('error')))
            return dat
        return get
    def call(t,op,**args):return submit(t,op,**args)()
    def sample(t,stage,expected,code=None,pending=None):
        before=now();data=call(t,'list');after=now()
        row=data['boxes'][0]
        report['samples'].append(dict(stage=stage,t=t,before=before,after=after,observed=row))
        check(len(data['boxes'])==1 and row['box_id']==refs[t]['box_id'] and row['generation']==1 and
             row['box_state']=='running' and row['reservation_held'] and row['state']==expected and
             row['quarantined']==(expected!='running') and row['workload_state']==('alive' if code is None else 'exited') and
             row['workload_exit_code']==code and before<=row['workload_sample_ns']<=after,stage+' wrong status '+str(row))
        if pending:check(row['pending']['op_id']==pending,'wrong pending')
        else:check(row['pending'] is None,'stale pending')
    try:
        for t in 'ABC':
            m=call(t,'provision',op_id='provision-'+t,task='control '+t)
            refs[t]={k:m[k] for k in ('box_id','generation')}
            sample(t,'idle-ready','running')
        tracked={p.pid:p.create_time() for p in psutil.Process().children(recursive=True)}
        # Real lifecycle hook only on this test's A; no process IDs or signals supplied.
        app=b._actors[refs['A']['box_id']].app
        app.close()
        check(app._child.returncode==0,'not graceful')
        report['clean_exit']=dict(code=app._child.returncode,confirmed_ns=now())
        sample('A','idle-close','exited',0)
        alive=submit('A','type',text='old reference',op_id='stale')('quarantined')
        check(alive['receipt']['state']=='REJECTED','dead reference')
        # Ordinary Save error: an empty subfolder already uses this synthetic filename.
        target=b.root/refs['B']['box_id']/'home'/'work-note.txt'
        target.mkdir(exist_ok=False)
        call('B','click',target='entry',op_id='b-entry');call('B','type',text='B-save-unavailable',op_id='b-type')
        x=submit('B','click',target='button',op_id='b-save-once')('outcome_unknown')
        check(x['receipt']['state']=='UNKNOWN' and target.is_dir() and not list(target.iterdir()),'save error')
        check(b._actors[refs['B']['box_id']].app._child.poll() is None,'worker died')
        sample('B','uncertain-app-alive','quarantined')
        submit('B','type',text='should not execute',op_id='disallowed')('quarantined')
        check(call('B','receipt',op_id='b-save-once')['receipt']==x['receipt'],'receipt replay')
        # C stays healthy. Sampling A/B must complete while C is dragging.
        drag=submit('C','drag',value=71,duration_ms=450,op_id='c-live')
        time.sleep(.09)
        sample('B','other-drag','quarantined');sample('A','other-drag','exited',0)
        data=drag();rec=data['receipt'];ev=[e for e in data['events'] if rec['started_ns']<=e['time_ns']<=rec['finished_ns']]
        check(all(ev[0]['time_ns']<z['before']<z['after']<ev[-1]['time_ns'] for z in report['samples'][-2:]),'blocked until other gesture')
        sample('C','after-drag','running')
        call('C','click',target='entry',op_id='c-entry');call('C','type',text='C alive',op_id='c-type')
        call('C','click',target='button',op_id='c-save')
        check((b.root/refs['C']['box_id']/'home'/'work-note.txt').read_bytes()==b'C alive\n','peer bytes')
        for t in 'ABC':
            call(t,'destroy',op_id='retire-'+t)
            check(not call(t,'list')['boxes'],'retired box stayed listed')
        verify(root);report['status']='PASS'
    finally:
        for p in c.values():p.close()
        report['cleanup']=b.close()
        left=[]
        for pid,at in tracked.items():
            try:
                if psutil.Process(pid).create_time()==at:left.append(pid)
            except psutil.NoSuchProcess:pass
        report.update(tracked=len(tracked),left=left)
        save(d/'report.json',report)
        (d/'calls.jsonl').write_text(''.join(json.dumps(v)+'\n' for v in log))
        check(not left and not b.root.exists() and not report['cleanup']['profiles'],'cleanup')
if __name__=='__main__':run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
