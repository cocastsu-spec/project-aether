#!/usr/bin/env python3
"""Secondary read-only gate. Never imports the application under review."""
from collections import Counter
import hashlib,json,sys
from pathlib import Path
from PIL import Image
PIN='640aa51cd00a4ff68808189c5de709fb1565968a7f647a4d2d6c71445f0d8f6d'
S='ABC'
def check(test,reason):
    if not test:raise ValueError(reason)
def sha(blob):return hashlib.sha256(blob).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def one(items):
    items=list(items)
    check(len(items)==1,'not unique')
    return items[0]
def audit(base):
    files={f.name:sha(f.read_bytes()) for f in base.iterdir() if f.name!='SHA256SUMS' and f.is_file() and not f.is_symlink()}
    manifest={name:digest for digest,name in (line.split('  ') for line in (base/'SHA256SUMS').read_text().splitlines())}
    check(files==manifest,'data manifest')
    report=read(base/'report.json')
    rows=[json.loads(l) for l in (base/'calls.jsonl').read_text().splitlines()]
    check(report['status']=='PASS_SCRIPTED_QT_ONLY' and report['source_manifest']==PIN,'wrong source')
    clients=report['seats']
    app_exit=report['instrumented_exit']
    box={t:clients[t]['identity']['box_id'] for t in S}
    sid={t:clients[t]['ready']['grant']['session_id'] for t in S}
    bid=report['broker_id']
    check(len(set(sid.values()))==len(set(box.values()))==3,'identity collision')
    check(len({clients[t]['identity'][k+'_pid'] for t in S for k in ('client','leader')})==6,'process collision')
    if app_exit:
        check(len({clients[t]['identity']['worker']['pid_namespace'] for t in S})==3,'worker namespaces')
    check(report['duplicate_issue_denied'],'duplicate slot')
    tools=['capabilities','capture','click','drag','list','observe','receipt','type']
    def inv(rec,live):
        n=len(live)
        ledger=rec['ledger']
        check(rec['broker_id']==bid and rec['owner_count']==ledger['active_entries']==n and set(rec['boxes'])=={box[t] for t in live},'ledger or fleet')
        check(ledger['mode']=='ADVISORY' and not ledger['hard_quota'] and not ledger['cleanup_pending'],'quota')
        check(ledger['reserved']=={key:value*n for key,value in dict(mib=84,mcpu=48,disk_mib=16,procs=6,surfaces=1,encoders=0).items()},'charge')
    inv(report['initial'],S)
    headers={};images=set();stored=set();nonces=set();clock=[];neg=Counter()
    def frame(rec,tag,stage):
        name=stage+'-'+tag+'.png'
        check(rec['png_file']==name and rec['png_sha256']==files[name] and files[name] not in images,'frame stale or forged')
        check(any(r['seat']==tag and r['action']=='capture' and r['data'].get('sha256')==files[name] for r in rows),'capture attribution')
        with Image.open(base/name) as im:
            check(im.size==(1024,640) and im.format=='PNG','format')
            head=sha(im.convert('RGB').crop((43,92,979,200)).tobytes())
        check(head==headers.setdefault(tag,head) and len(set(headers.values()))==len(headers),'image identity pixels')
        images.add(files[name])
    for tag in S:
        ready=clients[tag]['ready']
        ident=clients[tag]['identity']
        check(ready['broker']==bid and ready['pid']==ident['client_pid'] and ready['protocol']=='2025-11-25' and ready['tools']==tools,'MCP')
        check(ready['grant']==dict(seat=tag,box_id=box[tag],generation=1,session_id=sid[tag]),'wrong grant')
        check(ident['client_start']>0 and ident['leader_start']>0,'start identity')
        own=[r for r in rows if r['seat']==tag]
        caps=one(r['data'] for r in own if r['action']=='capabilities')
        check(caps['grant']==ready['grant'] and caps['isolation']=='offline' and caps['broker_id']==bid and not any(caps[k] for k in ['browser','desktop','network','durable_recovery','arbitrary_execution','hard_quota']),'scope')
        for peer in set(S)-{tag}:
            foreign=[r for r in own if r['arguments'].get('box_id')==box[peer]]
            check(sorted(r['action'] for r in foreign)==['capture','click','observe','type'] and all(r['data']=={'error':'unknown_box'} for r in foreign),'cross-box request')
            check(one(r for r in own if r['action']=='receipt' and r['arguments']['op_id']=='provision-'+peer)['data']=={'error':'unknown_receipt'},'foreign receipt')
            neg[tag+'→'+peer]+=1
        stale=one(r for r in own if r['arguments'].get('op_id')=='stale')
        check(stale['data']['error']=='stale_generation' and stale['data']['receipt']['state']=='REJECTED','stale')
        duplicate=[r['data'] for r in own if r['arguments'].get('op_id')=='duplicate']
        check([d.get('error') for d in duplicate]==[None,'already_recorded','op_id_conflict'] and duplicate[0]['receipt']==duplicate[1]['receipt'],'dedupe')
        frame(ready,tag,'initial')
    for row in rows:
        tag=row['seat'];d=row['data']
        check(row['session_id']==sid[tag] and row['received_ns']<=row['completed_ns'],'audit association')
        if 'box_id' in d:check(d['box_id']==box[tag] and d['generation']==1,'misrouted')
        if 'boxes' in d:check([b['box_id'] for b in d['boxes']]==[box[tag]],'listing')
        for k in ('receipt','last_receipt'):
            if k not in d:continue
            rec=d[k]
            check(rec['broker_id']==bid and rec['box_id']==box[tag] and rec['generation']==1 and
                  rec['accepted_ns']<=rec['started_ns']<=rec['finished_ns'],'bad receipt')
        if 'sample' in d:
            a,m,b=d['sample'];clock.append(b-a)
            check(a<=m<=b,'invalid monotonic sample')
        if d.get('events'):
            rec=d['receipt']
            check(rec['state']=='OBSERVED' and all(rec['started_ns']<=e['time_ns']<=rec['finished_ns'] for e in d['events']),'outside operation')
    check(report['clock']==dict(samples=len(clock),max_bound_ns=max(clock)),'clock summary')
    def action(t,op,method):
        return one(row for row in rows if row['seat']==t and row['action']==method and row['arguments'].get('op_id')==op)
    phases=report['stages']
    shape=['round1','round2','round3','backpressure']+(['fault','afterexit'] if app_exit else [])+['aftereof','last']
    check(list(phases)==shape,'stage list')
    stalled=report['slow_reader']
    victim=stalled['seat']
    rest=sorted(set(S)-{victim})
    check(stalled['verified_ns']<phases['backpressure']['issued_ns'] and
          stalled['queued_before']>=2 and stalled['queued_after']>=2 and
          stalled['requests']==stalled['resumed']['responses']==12,'reader stall')
    latest={tag:'' for tag in S}; sliders={tag:0 for tag in S};saves={tag:0 for tag in S};rotations=[];fresh={}
    stage_end=0
    for label in shape:
        p=phases[label]
        n=int(label[-1]) if label.startswith('round') else 0
        actors=list(S) if n else ([victim] if label=='fault' else rest[-1:] if label=='last' else rest)
        check(sorted(p['results'])==actors and sorted(p['committed'])==actors,'wrong cohort')
        check(stage_end<p['issued_ns']<p['prepared_after_ns']<p['scheduled_ns'],'phase order')
        roles={};text_ev=[];buttons=[];drag=[]
        for t in actors:
            c=p['committed'][t]; result=p['results'][t]
            plan=c['plan'];challenge=plan['nonce']
            check(c['prior']==latest[t] and c['saves']==saves[t] and c['slider']==sliders[t] and
                  p['issued_ns']<c['at_ns']<=p['prepared_after_ns'] and challenge not in nonces,'stale precondition')
            nonces.add(challenge)
            digest=sha(json.dumps([challenge,dict(box_id=box[t],generation=1),n,t,latest[t],sliders[t]],sort_keys=True).encode())
            word=['Gió','Nắng','Mây','Đồi'][int(digest[0],16)%4]
            parts=['/'+t+':'+word+'-',digest[:7],':'+digest[7:15]]
            role=('click','type','drag')[(S.index(t)+1-n)%3] if n else 'append'
            roles[role]=t
            if role=='drag':sliders[t]=(82 if sliders[t]<50 else 4)+int(digest[15:17],16)%14
            count=3+int(digest[18],16)%2 if role=='click' else 1
            check(plan==dict(digest=digest,nonce=challenge,role=role,parts=parts,slider=sliders[t],saves=count),'plan disagreement')
            for i,segment in enumerate(parts if role=='type' else [''.join(parts)]):
                op=label+('-part'+str(i) if role=='type' else '-seed')
                row=action(t,op,'type')
                q=row['data'];latest[t]+=segment
                ev=[e for e in q['events'] if e['widget']=='entry' and e['kind'] in ('input','key') and e.get('text')]
                check(''.join(e['text'] for e in ev)==row['arguments']['text']==segment and q['text']==latest[t] and q['dirty'],'typing')
                check(p['issued_ns']<row['received_ns']<row['completed_ns'],'stale mutation')
                if role=='type':text_ev.extend(ev)
            if role=='drag':
                drag=action(t,label+'-drag','drag')['data']['events']
                check(drag[0]['kind']=='press' and drag[-1]['kind']=='release' and
                      all(x['widget']=='slider' for x in drag),'not slider')
            for i in range(count):
                row=action(t,label+'-save'+(str(i) if role=='click' else ''),'click')
                d=row['data'];receipt=d['receipt'];saves[t]+=1
                check(p['scheduled_ns']<=receipt['accepted_ns'] and row['arguments']['target']=='button','not fresh')
                if label=='fault':
                    check(receipt['state']=='UNKNOWN' and d['error']=='outcome_unknown' and result['receipt']==receipt and result['quarantined'],'unsafe acknowledgement')
                    continue
                check(d['text']==latest[t] and d['slider']==sliders[t] and receipt['state']=='OBSERVED' and not d['dirty'] and d['saved_revision']==d['save_clicks']==saves[t],'unverified save')
                check([(e['kind'],e['widget']) for e in d['events']]==[('press','button'),('release','button')],'missing real click')
                if role=='click':buttons.append([e['time_ns'] for e in d['events']])
            disk=result['disk'];fn=label+'-'+t+'.txt';raw=(base/fn).read_bytes()
            check(raw==(latest[t]+'\n').encode() and disk['file']==fn and len(raw)==disk['bytes'] and
                  files[fn]==disk['sha256'] and files[fn] not in stored and
                  receipt['finished_ns']<=result['at_ns']<=disk['read_ns'],'wrong bytes/order')
            if label in ('afterexit','aftereof','last'):fresh.setdefault(label,{})[t]=len(raw)
            stored.add(files[fn]);stage_end=max(stage_end,disk['read_ns'])
            if label!='fault':
                check(result['text']==latest[t] and result['last']==receipt and result['saves']==saves[t],'client mismatch')
                frame(result,t,label)
        if n:
            motion=[x for x in drag if x['kind']=='move' and x['buttons']&1]
            lo,hi=buttons[0][1],buttons[-1][0]
            positions={x['x'] for x in motion if lo<x['time_ns']<hi}
            check(motion[0]['time_ns']<buttons[0][0]<lo<hi<buttons[-1][1]<motion[-1]['time_ns'] and
                  len(positions)>=2 and all(lo<e['time_ns']<hi for e in text_ev),'no triad overlap')
            check(len(positions)==p['overlap']['distinct_held_x_between_clicks'] and buttons==p['overlap']['clicks_ns'] and
                  len(text_ev)==sum(item[2] for item in p['overlap']['text_events_ns_and_count']),'incorrect summary')
            rotations.append(dict(round=n,roles=roles,held_slider_positions=len(positions),nonempty_text_events=len(text_ev),
                                  click_window_ms=round((hi-lo)/1e6,3),save_clicks=len(buttons)))
    disconnects=report['disconnects']
    check(list(disconnects)==[victim]+rest,'disconnect order')
    if app_exit:
        f=report['fault'];w=f['worker'];orig=clients[victim]['identity']['worker']; result=phases['fault']['results'][victim]; r=result['receipt']
        check(f['seat']==victim and all(w[k]==v for k,v in orig.items() if k!='ready_ns') and
              f['exit_code']==73 and f['armed_ns']<r['started_ns']<=w['save_callback_ns']<=r['finished_ns']<=f['confirmed_ns']<phases['afterexit']['issued_ns'] and
              w['sha256']==result['disk']['sha256'] and w['revision']==saves[victim],'wrong self-exit')
        q=action(victim,'fault-blocked','type')['data']
        check(q['error']=='quarantined' and q['receipt']['state']=='REJECTED' and not q.get('events'),'quarantine')
        check(max(r['disk']['read_ns'] for r in phases['afterexit']['results'].values())<disconnects[victim]['revoked_ns'],'post-exit work only after EOF')
    else:check('fault' not in report,'unexpected fault')
    live=set(S)
    for t,d in disconnects.items():
        live.remove(t);rec=d['receipt']
        check(d['state']=='destroyed' and d['reason']=='eof' and rec['state']=='OBSERVED' and rec['box_id']==box[t]
              and rec['broker_id']==bid and d['revoked_ns']<=rec['accepted_ns']<=rec['finished_ns']<=d['retired_ns']<=d['after']['at_ns'],'cleanup receipt')
        inv(d['after'],live)
        if live:check(d['after']['at_ns']<phases['aftereof' if len(live)==2 else 'last']['issued_ns'],'stale survivor')
    final=report['final']
    check(report['all_six_tracked_leaders_retired'] and final['profiles']==0 and not final['cleanup_pending'] and
          not final['ledger']['active_entries'] and not any(final['ledger']['reserved'].values()),'cleanup incomplete')
    check(len(stored)==sum(f.endswith('.txt') for f in files) and len(images)==sum(f.endswith('.png') for f in files),'file coverage')
    return dict(status='PASS_SCRIPTED_QT_ONLY',manifest=PIN,data_manifest=sha((base/'SHA256SUMS').read_bytes()),calls=len(rows),
                observed_clients=3,verified_png=len(images),verified_text_files=len(stored),rotations=rotations,
                denied_directed_pairs=sorted(neg),reader=stalled['seat'],queued=[stalled['queued_before'],stalled['queued_after']],
                self_exit=victim if app_exit else None,post_event_bytes=fresh,active_reservations=[3,2,1,0],clean=True)
if __name__=='__main__':
    print(json.dumps({Path(p).name:audit(Path(p)) for p in sys.argv[1:]},indent=2,ensure_ascii=False))
