#!/usr/bin/env python3
"""Recalculate a two-box verdict from receipts, Qt event intervals and PNGs.
Read-only: no GUI, broker import, process inspection or network.
"""
import argparse
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from PIL import Image

HERE=Path(__file__).resolve().parent
def require(cond,msg):
    if not cond: raise ValueError(msg)
def digest(data):return sha256(data).hexdigest()
def load(file):return json.loads(file.read_text(encoding='utf-8'))
def check_image(file, expected, edge):
    require(not file.is_symlink() and file.name==expected['file'] and
            digest(file.read_bytes())==expected['sha256'],'frame mislabelled or corrupt')
    with Image.open(file) as image:
        require(image.size==(1024,640) and image.format=='PNG','format')
        rgb=image.convert('RGB')
        header=digest(rgb.crop((44,91,980,200)).tobytes())
        status=digest(rgb.crop((45,520,975,593)).tobytes())
        entry=digest(rgb.crop((46,280,734,347)).tobytes())
        require(expected['identity']==header and expected['status']==status,'identity/status pixels')
        # Detect both edges of the dark green handle at a row outside the thin groove.
        handle=[x for x in range(46,978) if rgb.getpixel((x,461))==(20,102,88)]
        require(12<=len(handle)<=20 and abs((min(handle)+max(handle))/2-(55.5+9.12*edge))<3,
                'unexpected handle '+str((file.name,handle,edge)))
        require(abs(expected['slider_edge']-max(handle))<=5,'disagreement on slider')
    return header,status,entry

def audit(root,cycles):
    result=load(root/'result.json')
    manifest=load(root/'provenance.json')
    require(manifest['reviewer_sha256']==digest((HERE/'soak.py').read_bytes()),'reviewer digest')
    pins={p:d for d,p in (line.split() for line in (HERE/'pins.sha256').read_text().splitlines())}
    require(all(manifest['source'][p]==d for p,d in pins.items()),'dependency drift')
    require(manifest['source']['rc3-broker/SOURCE.sha256']=='3ec66f6fd50025e30b52aa17bd828f02fe761c25e6a0fb3331e73ea6511813e2'
        and manifest['source']['rc3-broker/broker.py']=='070de54dc752b514745e0e15498c6ee8a112401f5234ae3df884a00fb7d9438e','not pinned candidate')
    require(manifest['source']['graphics/_qt_worker.py']=='38f7c921e21d9fe86dc9a9d00b1a3c5c3c93e43ba96bbbd8451737f7a0e0d84b','worker changed')
    require(all(digest((HERE/'snapshot'/k).read_bytes())==v for k,v in manifest['source'].items()
                if k in pins or k in {'rc3-broker/'+name for name in ['broker.py','console.py','control.py','fixture_panel.py','replay.py','test_broker.py']}),'packaged snapshot mismatch')
    rows=[json.loads(x) for x in (root/'events.jsonl').read_text(encoding='utf-8').splitlines()]
    def allof(kind):return [r for r in rows if r['kind']==kind]
    require(rows[0]['kind']=='baseline' and rows[-1]['kind']=='cleanup' and not allof('failure'),'incomplete run')
    def timestamp(r):return datetime.fromisoformat(r['utc']).timestamp()
    require(all(x['seconds']<=y['seconds'] and timestamp(x)<=timestamp(y) for x,y in zip(rows,rows[1:])),'out-of-order clocks')
    for r in rows:
        require(abs((timestamp(r)-timestamp(rows[0]))-(r['seconds']-rows[0]['seconds']))<.3,'clock drift')
    started=allof('paired')
    ended=allof('paired_complete')
    require(len(started)==len(ended)==1 and abs(ended[0]['duration']-ended[0]['seconds']+started[0]['seconds'])<.01,'paired run time')
    require(10*(cycles-1)<=ended[0]['duration']<=596 and 0<rows[-1]['seconds']<=600,'duration')
    b=started[0]['broker']
    opens=allof('provision')
    closes=allof('destroy')
    require([e['tag'] for e in opens]==[e['tag'] for e in closes]==['A','B'],'wrong lifecycle')
    boxes={o['tag']:o['reference']['box_id'] for o in opens}
    require(len(set(boxes.values()))==2 and all(o['reference']['generation']==1 for o in opens),'identity collision')
    pids={o['tag']:{p for p,_ in o['processes']} for o in opens}
    require(not pids['A']&pids['B'] and min(map(len,pids.values()))>=2,'worker overlap by PID')
    count={};seen=set()
    def receipt(r,tag,what,source='mcp',want='OBSERVED'):
        require(r['box_id']==boxes[tag] and r['broker_id']==b and r['generation']==1,'wrong receipt identity')
        require(r['state']==want and r['action']==what and r['source']==source,'wrong action or receipt')
        require(r['accepted_ns']<=r['started_ns']<=r['finished_ns'],'bad operation clock')
        if want=='OBSERVED':require(r['expected_generation']==(0 if what=='provision' else 1),'bad generation')
        require(r['op_id'] not in seen,'reused op_id')
        seen.add(r['op_id'])
        count[what]=count.get(what,0)+1
    def budget(r,n):
        costs={'mib':84,'mcpu':48,'disk_mib':16,'surfaces':1,'procs':6,'encoders':0}
        require(r['reserved']=={k:n*v for k,v in costs.items()},'bad reservations')
    for i,o in enumerate(opens):
        receipt(o['receipt'],o['tag'],'provision')
        budget(o,i+1)
    rounds=allof('round')
    require(len(rounds)==cycles+1,'paired rounds plus surviving B')
    files=set();frames=set();headers={};revisions={};entries=set()
    overlaps=[];cpu=[];rss=[];latencies=[];controls=[];changes=0
    current={'A':'','B':''}
    prev={o['tag']:o['receipt'] for o in opens}
    for i,r in enumerate(rounds,1):
        tags='AB' if i<=cycles else 'B'
        require(r['number']==i and sorted(r['boxes'])==list(tags),'wrong round or lane')
        if tags=='AB':
            require(0<r['seconds']-started[0]['seconds']-10*(i-1)<4,'tick outside expected window')
        budget(r,len(tags))
        resource=r['resources']
        require(set(resource['descendant_pids'])==set().union(*(pids[t] for t in tags)),'worker count drift')
        cpu.append(resource['descendant_cpu_sec'])
        if tags=='AB':
            rss.append(resource['descendant_rss_mib'])
            controls.append(resource['reviewer_rss_mib'])
        held=[]
        motions={}
        for t in tags:
            rec=r['boxes'][t]
            for part,method,source in [('drag','drag','mcp'),('edit','append','panel'),('save','click','mcp')]:
                rr=rec[part]
                receipt(rr,t,method,source)
                require(rr['sequence']>prev[t]['sequence'] and rr['accepted_ns']>=prev[t]['finished_ns'],'non-FIFO write')
                prev[t]=rr
                if part=='save':latencies.append((rr['finished_ns']-rr['accepted_ns'])/1e6)
            events=rec['drag_events']
            require(len(events)>=6 and [e['kind'] for e in events]==['press']+['move']*(len(events)-2)+['release'],'drag shape')
            require(all(e['widget']=='slider' for e in events),'wrong widget')
            times=[rec['drag']['started_ns']]+[e['time_ns'] for e in events]+[rec['drag']['finished_ns']]
            require(times==sorted(times),'drag time')
            held.append((times[1],times[-2]))
            motions[t]=times[2:-2]
            require(len(rec['key_events'])==4 and all(e['kind']=='key' and e['widget']=='entry'
                    and rec['edit']['started_ns']<=e['time_ns']<=rec['edit']['finished_ns'] for e in rec['key_events']),'missing keystrokes')
            flags={'text_order','no_foreign_marker','click_count','dirty_after_edit','clean_after_save','revision','entry_status','save_status'}
            require(set(rec['checks'])==flags and all(v is True for v in rec['checks'].values()),'note checks')
            require(rec['status_after'].endswith('revision '+str(i)) and rec['status_before'].startswith('Unsaved'),'save UI')
            current[t]+=f'{t.lower()}{i:02d}'
            require(digest((current[t]+'\n').encode('ascii'))==rec['file_sha256'] and rec['save_count']==i,'wrong profile contents')
            target={'A':18 if i%2 else 32,'B':82 if i%2 else 68}[t] if tags=='AB' else 92
            require(rec['target']==target,'wrong drag target')
            filename=f'{t}-{i:02d}.png'
            picture=rec['picture']
            h,revision,entry=check_image(root/'shots'/filename,picture,target)
            require(h==headers.setdefault(t,h) and revision==revisions.setdefault(i,revision),'header or revision drift')
            require(entry not in entries and picture['sha256'] not in frames,'repeated entry or frame')
            files.add(filename);entries.add(entry);frames.add(picture['sha256'])
        if tags=='AB':
            lo=max(a for a,z in held)
            hi=min(z for a,z in held)
            window=round((hi-lo)/1e6,3)
            require(window==r['overlap_ms'] and window>100,'bad overlap')
            merged=sorted((ts,t) for t in tags for ts in motions[t] if lo<ts<hi)
            require(all(sum(t==tag for _,t in merged)>=3 for tag in tags),'not enough movement in overlap')
            switches=sum(a[1]!=b[1] for a,b in zip(merged,merged[1:]))
            require(switches>=3,'not interleaved')
            changes+=switches
            overlaps.append(window)
    require(len(set(headers.values()))==2 and len(set(revisions.values()))==cycles+1,'duplicate profile or revision pixels')
    require(files=={f.name for f in (root/'shots').iterdir()},'frame inventory')
    require(cpu==sorted(cpu),'CPU counter regression')
    require(overlaps==result['paired_overlaps_ms'] and result['unique_images']==len(frames),'incorrect aggregate')
    neg=allof('negative')
    codes=[x['reason'] for x in neg]
    expected=Counter(unknown_box=4,unknown_receipt=2,permission_denied=2,stale_generation=4,
            already_recorded=3,op_id_conflict=2,outcome_unknown=1,quarantined=2)
    require(Counter(codes)==expected and codes==result['negatives'],'negative coverage')
    stale=[r['receipt'] for r in neg if r['reason']=='stale_generation']
    require({(r['box_id'],r['action']) for r in stale}=={(v,m) for v in boxes.values() for m in ('click','destroy')}
            and all(r['state']=='REJECTED' and r['expected_generation']==0 and r['generation']==1 for r in stale),'stale accepted')
    lost=next(r['receipt'] for r in neg if r['reason']=='outcome_unknown')
    receipt(lost,'A','click',want='UNKNOWN')
    dup=[r['receipt'] for r in neg if r['reason']=='already_recorded']
    require(dup==[rounds[0]['boxes'][t]['save'] for t in 'AB']+[lost],'duplicate receipt mismatch')
    q=[x for x in neg if x['reason']=='quarantined']
    require([x['action'] for x in q]==['click','capture'],'quarantine coverage')
    receipt(q[0]['receipt'],'A','click',want='REJECTED')
    ack=allof('ack_loss_control')
    require(len(ack)==1 and ack[0]['simulated'] and ack[0]['original_click_returns']==1,'missing lost ack or extra dispatch')
    start_b=rounds[-1]['boxes']['B']['drag']['accepted_ns']
    require(prev['A']['finished_ns']<lost['accepted_ns']<q[0]['receipt']['accepted_ns']<
            closes[0]['receipt']['accepted_ns']<closes[0]['receipt']['finished_ns']<start_b<
            prev['B']['finished_ns']<closes[1]['receipt']['accepted_ns'],'survivor ordering')
    for idx,c in enumerate(closes):
        receipt(c['receipt'],c['tag'],'destroy')
        budget(c,1-idx)
        require(not c['unreaped'] and c['missing_profile'],'incomplete teardown')
    final=rows[-1]
    report=final['report']
    ledger=report['ledger']
    require(final['clean'] and not final['leftover'] and not final['profile_root_exists'] and not report['profiles']
             and not report['cleanup_pending'] and not ledger['active_entries'] and not any(ledger['reserved'].values()),'leaked profile, PID or cost')
    require(result['status']=='PASS_QT_BROKER_ONLY' and result['planned_rounds']==cycles and result['clean'],'not a live pass')
    require(abs(result['elapsed_seconds']-final['seconds'])<.01 and result['sampled_descendant_cpu_seconds']==cpu[-1],'elapsed or CPU mismatch')
    return dict(verdict='OFFLINE_RECEIPTS_AND_PIXELS_VERIFIED',run_utc=[rows[0]['utc'],final['utc']],
        cycles=cycles,total_s=result['elapsed_seconds'],paired_s=result['paired_completed_seconds'],
        first_and_last_paired_s=[rounds[0]['seconds'],rounds[-2]['seconds']],interleaved_motion_switches=changes,
        overlap_ms_min_median_max=[min(overlaps),round(median(overlaps),3),max(overlaps)],held_overlap_total_s=round(sum(overlaps)/1000,4),
        verified_saves=len(frames),key_events_including_end=len(frames)*4,typed_characters=len(frames)*3,frames=len(frames),
        negative_outcomes=dict(Counter(codes)),survivor_after_a_destroyed=True,teardown_clean=True,
        sampled_rss_mib_first_median_last_max=[rss[0],round(median(rss),2),rss[-1],max(rss)],
        reviewer_sampled_peak_mib=max(controls),sampled_descendant_cpu_s=cpu[-1],
        paired_descendant_cpu_delta_s=round(cpu[-2]-cpu[0],3),
        accepted_to_observed_click_ms_min_median_max=[round(n,3) for n in (min(latencies),median(latencies),max(latencies))],
        limitations=['Read-only recheck, not independent attestation or live replication.',
        'Cumulative child CPU sampled while alive; brief launch/teardown work can be missed. Summed RSS counts some shared pages repeatedly.',
        'Paired windows are intermittent. This is neither a continuous 10-minute drag nor an estimate of capacity.',
        'In-process broker channels; no real MCP transport, user desktop, user credentials or live website.',
        'Simulated acknowledgement loss after a real Save click; no host, controller or process crash.'])
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('evidence',type=Path)
    p.add_argument('--cycles',type=int,choices=range(2,61),default=60)
    a=p.parse_args()
    print(json.dumps(audit(a.evidence,a.cycles),indent=2))
