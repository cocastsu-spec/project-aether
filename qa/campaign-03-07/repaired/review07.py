"""Read-only public MCP and local controller crash/recreate evidence reconciliation."""
import json,sys,base64
from pathlib import Path
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parent))
from install import check,sha,PIN
S='ABC'
def read(p):return json.loads(p.read_text(encoding='utf8'))
def jsonlines(p):return [json.loads(r) for r in p.read_text(encoding='utf8').splitlines()]
def one(seq):
    x=list(seq);check(len(x)==1,'not exactly once');return x[0]
def wire(d,t,calls):
    pairs=jsonlines(d/(t+'-wire.jsonl'))
    check(pairs[0]['method']=='initialize' and pairs[1]['result']['protocolVersion']=='2025-11-25' and pairs[2]['method']=='notifications/initialized' and pairs[3]['method']=='tools/list','handshake')
    tools=[z['name'] for z in pairs[4]['result']['tools']]
    req=pairs[5::2];resp=pairs[6::2]
    check(len(req)==len(resp)==len(calls),'wrong command count')
    for q,r,c in zip(req,resp,calls):
        name='aether_'+c['op']
        check(q['id']==r['id'] and name in tools and q['method']=='tools/call' and q['params']==dict(name=name,arguments=c['args']),'RPC trace')
        blocks=r['result']['content']
        check(json.loads(blocks[0]['text'])==c['data'] and r['result']['isError']==('error' in c['data']),'response mismatch')
        if 'file' in c:check(base64.b64decode(blocks[1]['data'],validate=True)==(d/c['file']).read_bytes(),'PNG unequal')
    return [q['id'] for q in req if q['params']['name']=='aether_list']
def review(d,expected_pin=PIN):
    r=read(d/'report.json');calls=jsonlines(d/'calls.jsonl')
    check(r['completed'] and r['provenance']['source_sha256']==expected_pin,'wrong pin')
    ack=one(q for q in calls if q['args'].get('op_id')=='crash-once' and q['op']=='click')
    rc=ack['data']['receipt'];exit=r['exiting'];ready=r['initial']['A']['worker']
    check(ack['seat']=='A' and ack['args']['target']=='button' and ack['data']['quarantined'] and ack['data']['error']=='outcome_unknown' and rc['state']=='UNKNOWN','incorrect outcome')
    check(all(ready[k]==exit[k] for k in ready if k!='ready_ns') and r['exit_code']==73 and exit['revision']==2 and
          ready['ready_ns']<r['armed_ns']<ack['start_ns']<=rc['started_ns']<=exit['save_callback_ns']<=rc['finished_ns']<=ack['finish_ns']<=r['confirmed_ns'],'exit correlation')
    uncertain=(d/'uncertain-A.txt').read_bytes()
    check(uncertain==(r['markers']['A']+' - lost acknowledgement\n').encode() and exit['sha256']==sha(uncertain),'ack ambiguity')
    reads=[c for c in calls if c['op']=='receipt']
    check(len(reads)==2 and all(x['data']=={'receipt':rc} for x in reads) and reads[1]['start_ns']>r['initial']['A2']['at_ns'],'receipt rewritten')
    idmap={k:v['ref']['box_id'] for k,v in r['initial'].items()}
    check(len(set(idmap.values()))==4 and set(idmap)=={'A','B','C','A2'},'old identity reused')
    rev=one(x for x in calls if x['args'].get('op_id')=='destroy-A-old')
    check(rev['data']['state']=='destroyed' and rev['finish_ns']<r['initial']['A2']['at_ns'],'profile teardown')
    denied=one(q for q in calls if q['args'].get('op_id')=='must-not-mutate')
    check(denied['data']['receipt']['state']=='REJECTED' and denied['data']['error']=='quarantined','UNKNOWN not fenced')
    check(not any(q['op']=='click' and q['args'].get('box_id')==idmap['A'] and q['seat']=='A' and q['start_ns']>ack['start_ns'] for q in calls),'repeated Save')
    stale=one(q for q in calls if q['args'].get('op_id')=='after-recycle-old-ref')
    oldgen=one(q for q in calls if q['args'].get('op_id')=='after-recycle-old-gen')
    check(stale['args']['box_id']==idmap['A'] and stale['data']['error']=='unknown_box' and oldgen['data']['error']=='stale_generation','stale grant accepted')
    rows=[];rpc_ids=[];per={};wire_present=(d/'A-wire.jsonl').is_file()
    masks={}
    for t in S:
        own=[q for q in calls if q['seat']==t]
        if wire_present:rpc_ids.extend(wire(d,t,own))
        for q in own:
            data=q['data'];args=q['args']
            if 'receipt' in data:
                rec=data['receipt'];check(rec['broker_id']==r['issuer'] and rec['op_id']==args['op_id'],'wrong issuer')
            if 'file' in q:
                p=d/q['file'];check(sha(p.read_bytes())==data['sha256'] and data['box_id']==args['box_id'],'capture')
                im=Image.open(p).convert('RGB');check(im.size==(1024,640),'geometry')
                fg=sha(im.crop((36,90,982,201)).tobytes())
                check(masks.setdefault(data['box_id'],fg)==fg,'header swapped')
        for phase in ('before','after'):
            cohort=dict(idmap);cohort['A']=idmap['A' if phase=='before' else 'A2']
            for peer in S:
                if t==peer:continue
                foreign=[q for q in own if q['args'].get('box_id')==cohort[peer] and ((q['start_ns']<ack['start_ns']) if phase=='before' else (q['start_ns']>r['initial']['A2']['at_ns']))]
                check(sorted(q['op'] for q in foreign)==['capture','click','observe','type'] and all(q['data']==dict(error='unknown_box') for q in foreign),'cross-scope accepted')
        if t=='A':continue
        drag=one(q for q in own if q['op']=='drag');rec=drag['data']['receipt']
        ev=[x for x in drag['data']['events'] if rec['started_ns']<=x['time_ns']<=rec['finished_ns']]
        before=[x for x in ev if x['kind']=='move' and x['time_ns']<exit['save_callback_ns']]
        after=[x for x in ev if x['kind']=='move' and x['time_ns']>r['confirmed_ns']]
        check(ev[0]['kind']=='press' and ev[-1]['kind']=='release' and ev[-1]['time_ns']-ev[0]['time_ns']>=1_100_000_000 and len(before)>1 and len(after)>1 and len({x['x'] for x in after})>1,'peer not moving')
        appended=one(q for q in own if q['args'].get('op_id')=='after-exit-'+t+'-type')
        saved=one(q for q in own if q['args'].get('op_id')=='after-exit-'+t+'-save')
        check(r['confirmed_ns']<appended['start_ns']<saved['start_ns']<saved['finish_ns']<rev['start_ns'],'no fresh input after exit')
        check((d/('after-exit-'+t+'.txt')).read_bytes()==(r['markers'][t]+appended['args']['text']+'\n').encode(),'post-exit file')
        per[t]=[len(before),len(after)]
    check(len(set(masks.values()))==4,'identity crop collision')
    for t in S:
        check((d/('baseline-'+t+'.txt')).read_bytes()==(r['markers'][t]+'\n').encode(),'pre-fault bytes')
        new=one(q for q in calls if q['args'].get('op_id')=='fresh-'+t+'-type')
        base='' if t=='A' else (d/('after-exit-'+t+'.txt')).read_text().rstrip('\n')
        check((d/('fresh-'+t+'.txt')).read_bytes()==(base+new['args']['text']+'\n').encode(),'blank replacement or peers')
    seen=[x for x in calls if x['op']=='list']
    for i,q in enumerate(seen):
        box=one(q['data']['boxes'])
        check(q['seat']=='A' and box['box_id']==idmap['A'] and q['start_ns']>r['confirmed_ns'] and box['quarantined'] and not box['pending'],'bad list')
        visible=(box.get('state')=='failed' and box.get('box_state')=='running' and box.get('workload_state')=='exited' and box.get('workload_exit_code')==73 and box.get('reservation_held') is True)
        rows.append(dict(public_rpc_id=rpc_ids[i] if wire_present else None,ms_since_exit_confirmed=round((q['start_ns']-r['confirmed_ns'])/1e6,6),row=box,explicit_dead_app_distinguished=visible))
    check(len(rows) in (1,2) and (len(rows)==1 or rows[-1]['ms_since_exit_confirmed']>500),'delayed list absent')
    inv=[z['entries'] for z in r['inventory']]
    check(inv==[3,3,2,3,2,1,0] and all(x['reserved']['surfaces']==x['entries'] for x in r['inventory']),'reservation accounting')
    final=r['cleanup']
    check(r['tracked_count']>=12 and r['root_gone'] and not r['left'] and not final['profiles'] and not final['cleanup_pending'] and not any(final['ledger']['reserved'].values()),'cleanup')
    return dict(public_application_status='PASS' if all(x['explicit_dead_app_distinguished'] for x in rows) else 'FAIL',
        transport='MCP stdio' if wire_present else 'Broker client',scope='cooperative app crash and explicit clean replacement only',calls=len(calls),exit=73,
        status_samples=rows,unknown_receipts_unchanged=len(reads),save_attempts_at_fault=1,peer_moves_before_and_after=per,denied_other_box_calls=48,
        independent_visible_headers=len(masks),validated_saved_files=9,reservation_counts=inv,tracked_and_retired=r['tracked_count'],clean=True)
if __name__=='__main__':
    print(json.dumps({Path(p).name:review(Path(p)) for p in sys.argv[1:]},indent=2))
